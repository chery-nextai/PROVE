from sqlglot import exp as sql_exp
import sqlglot
from prove.records import ReasoningState, ExecRecord, DBExecRecord


def _join_inflation_evidence(state: ReasoningState, sql: str) -> str:
    """Deterministic row-grain evidence (Exp-5): does a JOIN inflate rows?

    For SELECT aggregates (COUNT/SUM/AVG, non-DISTINCT) whose column belongs to a
    table that participates in a one-to-many JOIN, the aggregate over-counts. We
    execute a per-join probe: GROUP BY the JOIN's left-side column, HAVING COUNT(*)>1.
    Evidence-only — never auto-fixes (BIRD 1286/1302: DISTINCT may be gold-conflicting).
    """
    try:
        ast = sqlglot.parse_one(sql, read=state.schema.dialect)
    except Exception:
        return ""
    joins = list(ast.find_all(sql_exp.Join))
    aggs = list(ast.find_all(sql_exp.Count, sql_exp.Sum, sql_exp.Avg))
    if not joins or not aggs:
        return ""

    alias_map: dict[str, str] = {}
    for t in ast.find_all(sql_exp.Table):
        alias_map[t.name] = t.name
        if t.alias:
            alias_map[t.alias] = t.name

    agg_tables: set[str] = set()
    for a in aggs:
        col = a.find(sql_exp.Column)
        if col is None:
            continue
        t = alias_map.get(col.table or "")
        if t:
            agg_tables.add(t.lower())

    findings = []
    for j in joins:
        on = j.args.get("on")
        if on is None:
            continue
        for pair in on.find_all(sql_exp.EQ):
            l, r = pair.left, pair.right
            if not (isinstance(l, sql_exp.Column) and isinstance(r, sql_exp.Column)):
                continue
            lt, rt = alias_map.get(l.table or ""), alias_map.get(r.table or "")
            if not lt or not rt:
                continue
            if lt.lower() in agg_tables:
                inflated_t, other_t, key_col = lt, rt, l
            elif rt.lower() in agg_tables:
                inflated_t, other_t, key_col = rt, lt, r
            else:
                continue
            q=state.schema.identifier
            probe = (
                f"SELECT 1 FROM {q(lt)} JOIN {q(rt)} ON {q(lt)}.{q(l.name)} = {q(rt)}.{q(r.name)} "
                f"GROUP BY {q(inflated_t)}.{q(key_col.name)} HAVING COUNT(*) > 1 LIMIT 1"
            )
            ok, rows, err = state.schema.execute_sql(probe)
            state.inc_db()
            if state.diagnosis is not None:
                state.diagnosis.db_exec_log.append(DBExecRecord(
                    purpose="g2_rowgrain_probe",
                    exec=ExecRecord(sql=probe, ok=ok, row_count=len(rows),
                                    sample=rows[:5], error=err),
                ))
            if ok and rows:
                findings.append(
                    f"JOIN {lt}-{other_t} is one-to-many (inflates rows); "
                    f"aggregate on {inflated_t} may over-count"
                )
    return "; ".join(findings[:2])


def _literal_membership_evidence(state: ReasoningState, sql: str) -> str:
    """Deterministic value-literal check (zero LLM): string literals that match a
    column value ONLY after stripping whitespace are a grounded error signature.

    Motivated by the Spider test-suite caliber switch (2026-10): candidates with
    ' APG' / 'Aberdeen ' style literals were invisible to single-DB execution
    (the pristine DB happens to contain no padded values) yet fail on ~50 of the
    64 distilled DB variants — 12 of the 26 corr-caliber regressions in the v1
    run were exactly this class. Single-DB execution cannot see it; a membership
    probe can: the stripped literal EXISTS while the literal as written does NOT.

    Returns an evidence string (empty when no finding / nothing checkable). The
    caller passes it to G2 via extra_evidence — the LLM decides whether to fix,
    keeping this deterministic layer advisory (no hard reject: LIKE patterns,
    quoted fragments, and case-normalized domains are all legal).
    """
    try:
        ast = sqlglot.parse_one(sql, read=state.schema.dialect)
    except Exception:
        return ""
    lits = [x for x in ast.find_all(sql_exp.Literal) if x.is_string]
    findings: list[str] = []
    for lit in lits[:4]:
        raw = str(lit.this)
        if raw == raw.strip():
            continue  # not a whitespace-pollution suspect
        node = lit
        while node is not None and not isinstance(
                node, (sql_exp.EQ, sql_exp.NEQ, sql_exp.Like, sql_exp.GT,
                       sql_exp.LT, sql_exp.GTE, sql_exp.LTE)):
            node = node.parent
        col = node.this.find(sql_exp.Column) if node is not None else None
        if node is None or col is None:
            continue
        # alias -> table resolution within the query (same strategy as acceptance D1)
        tname, tbl = col.table, None
        for t in ast.find_all(sql_exp.Table):
            if (t.alias_or_name or "").lower() == (tname or "").lower():
                tbl = t.name
                break
        cs = state.schema.column_schema(tbl or "", col.name) if tbl else None
        if cs is None:
            for t in state.schema.tables:
                cs = t.column(col.name)
                if cs is not None:
                    tbl = t.name
                    break
        if cs is None or tbl is None:
            continue
        qtable,qcol=state.schema.identifier(tbl),state.schema.identifier(cs.name)
        esc = raw.replace("'", "''")
        stripped = raw.strip().replace("'", "''")
        ok1, r1, _ = state.schema.execute_sql(
            f"SELECT 1 FROM {qtable} WHERE {qcol} = '{esc}' LIMIT 1")
        state.inc_db()
        if not ok1:
            continue
        if r1:
            # Literal as written EXISTS — but if the column's value domain itself
            # carries padding (values differing from their TRIM), a bare equality
            # is brittle: it works on this DB snapshot yet diverges on
            # whitespace-normalized variants (flight_2 ' APG' class). Flag it so
            # semantic review can consider the TRIM(col) = 'stripped' form (corrected-gold
            # convention for such columns).
            ok3, r3, _ = state.schema.execute_sql(
                f"SELECT 1 FROM {qtable} WHERE {qcol} IS NOT NULL "
                f"AND {qcol} != TRIM({qcol}) LIMIT 1")
            state.inc_db()
            if ok3 and r3:
                findings.append(
                    f"value-literal: {tbl}.{cs.name} value domain itself carries "
                    f"whitespace padding (some values differ from their TRIM) and "
                    f"the literal '{raw}' relies on the padded form; a "
                    f"whitespace-normalized copy of this DB would NOT match — "
                    f"consider TRIM({cs.name}) = '{raw.strip()}' instead")
            continue
        ok2, r2, _ = state.schema.execute_sql(
            f"SELECT 1 FROM {qtable} WHERE {qcol} = '{stripped}' LIMIT 1")
        state.inc_db()
        if ok2 and r2:
            findings.append(
                f"value-literal: '{raw}' does NOT exist in {tbl}.{cs.name}, but "
                f"'{raw.strip()}' DOES — the literal carries stray whitespace "
                f"(likely from question tokenization); single-DB execution may "
                f"mask it, use the trimmed value")
    if not findings:
        return ""
    return " | ".join(findings)
