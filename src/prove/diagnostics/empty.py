from __future__ import annotations
from sqlglot import exp
import re
import sqlglot
from prove.records import ReasoningState, ExecRecord, GateRecord, ProbeRecord, DBExecRecord


_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


_AGG_RE = re.compile(r"\b(COUNT|SUM|AVG|MIN|MAX|TOTAL)\s*\(", re.IGNORECASE)


def is_effectively_empty(rows, sql: str) -> bool:
    """0 rows, or a single aggregate cell returning 0/NULL — both warrant value probes.

    count(*) returning [(0,)] from a value mismatch ('APG' vs ' APG') looks non-empty
    to a row-count check, so G1 never fired on it (8 BIRD/Spider evidence cases).
    """
    if len(rows) == 0:
        return True
    return (len(rows) == 1 and len(rows[0]) == 1
            and rows[0][0] in (0, "0", None) and bool(_AGG_RE.search(sql)))


def _log_db(state, purpose, sql, ok, rows, err=None):
    if state.diagnosis is not None:
        state.diagnosis.db_exec_log.append(DBExecRecord(
            purpose=purpose,
            exec=ExecRecord(sql=sql, ok=ok, row_count=len(rows), sample=rows[:5], error=err),
        ))


def _classify(literal: str, db_value: str) -> str:
    if db_value == literal:
        return "exact"
    if db_value.lower() == literal.lower():
        return "case"
    if db_value.strip() == literal.strip():
        return "whitespace"
    return "fuzzy"


def _find_db_value(state: ReasoningState, table: str, col: str, literal: str,
                   probes: list[ProbeRecord]) -> str | None:
    """Search DB for a real value close to `literal` in `table.col`. Returns matched value.

    `table`/`col` come from the LLM-generated candidate SQL, so they are validated against
    the schema and the identifier grammar BEFORE being interpolated into the probe query —
    prevents SQL injection / malformed identifiers from a hostile or noisy candidate.
    """
    if state.schema.dialect == "sqlite" and (not _IDENT_RE.fullmatch(table) or not _IDENT_RE.fullmatch(col)):
        return None
    if state.schema.column_schema(table, col) is None:
        return None
    safe = literal.replace("'", "''")
    table_sql,col_sql=state.schema.identifier(table),state.schema.identifier(col)
    query = (
        f"SELECT DISTINCT {col_sql} FROM {table_sql} "
        f"WHERE LOWER({col_sql}) LIKE LOWER('%{safe}%') "
        f"OR TRIM(LOWER({col_sql})) = TRIM(LOWER('{safe}')) LIMIT 10"
    )
    ok, rows, err = state.schema.execute_sql(query)
    state.inc_db()
    _log_db(state, "g1_value_match", query, ok, rows, err)
    probes.append(ProbeRecord(
        purpose="value_match",
        exec=ExecRecord(sql=query, ok=ok, row_count=len(rows), sample=rows[:5], error=err),
        finding=f"search '{literal}' in {table}.{col}",
    ))
    if not ok or not rows:
        return None
    for r in rows:
        v = r[0]
        if v is None:
            continue
        s = _classify(literal, str(v))
        if s != "fuzzy":
            return str(v)
    # Non-exact/case/whitespace matches are REJECTED: a LIKE substring hit (e.g.
    # searching 'APG' finding 'Papgar') is a guess, not evidence — applying it
    # would replace the literal with an unrelated value. Abstain and let the
    # next probe (relax-WHERE / JOIN direction) or semantic review handle the root cause.
    return None


def _replace_literal(sql: str, old_literal: str, new_literal: str) -> str:
    """Replace a quoted string literal in SQL (exact, quoted, first occurrence)."""
    quoted_old = f"'{old_literal}'"
    quoted_new = f"'{new_literal.replace(chr(39), chr(39) * 2)}'"
    if quoted_old in sql:
        return sql.replace(quoted_old, quoted_new, 1)
    return sql


def _trim_predicate_rewrite(ast: "sqlglot.exp.Expression",
                            pred: "sqlglot.exp.EQ",
                            col: "sqlglot.exp.Column", dialect="sqlite") -> str | None:
    """Whitespace form mismatch fix (Plan A): rewrite col = 'lit' to
    TRIM(col) = 'lit' instead of replacing the literal with the DB's padded
    form. Form-agnostic: passes the padded primary DB AND every whitespace-
    normalized distilled variant; the literal stays identical to the question
    text, which also removes G2's [value] flag at the source (hero_v3
    postmortem: literal-swap repairs were coin-flipped by G2 verdict drift).
    Column-on-right predicates and non-EQ predicates fall back to the caller's
    literal replacement. Returns the rewritten SQL or None.
    """
    if not isinstance(pred.this, exp.Column):
        return None
    pred.set("this", exp.Trim(this=col.copy()))
    return ast.sql(dialect=dialect)


def _value_fix(state: ReasoningState, sql: str,
               probes: list[ProbeRecord]) -> tuple[str | None, str | None]:
    """Try to fix an empty result caused by a WHERE value mismatch.

    Returns (fixed_sql, finding). If no value mismatch found, (None, None).
    """
    try:
        ast = sqlglot.parse_one(sql, read=state.schema.dialect)
    except Exception:
        return None, None

    alias_map: dict[str, str] = {}
    from_tables: list[str] = []
    for t in ast.find_all(exp.Table):
        alias_map[t.name] = t.name
        from_tables.append(t.name)
        if t.alias:
            alias_map[t.alias] = t.name

    where = ast.find(exp.Where)
    if where is None:
        return None, None

    for pred in where.find_all(exp.EQ, exp.NEQ, exp.Like):
        for col_c, val_c in [(pred.left, pred.right), (pred.right, pred.left)]:
            if not isinstance(col_c, exp.Column) or not isinstance(val_c, exp.Literal):
                continue
            if not val_c.is_string:
                continue
            literal = val_c.this
            tbl_alias = col_c.table
            if tbl_alias:
                table_name = alias_map.get(tbl_alias)
            elif len(from_tables) == 1:
                table_name = from_tables[0]
            else:
                continue
            if not table_name:
                continue
            cs = state.schema.column_schema(table_name, col_c.name)
            if cs is None:
                continue
            matched = _find_db_value(state, table_name, col_c.name, literal, probes)
            if matched is None or matched == literal:
                continue
            if _classify(literal, matched) == "whitespace" and isinstance(pred, exp.EQ):
                # Plan A: TRIM-predicate rewrite preferred over literal swap —
                # form-agnostic, keeps the question-text literal, survives the
                # official distilled-DB variants. Fallback: literal swap.
                # Dialect guard: the rewrite re-renders the AST via sqlglot's
                # sqlite dialect — non-sqlite backends (mysql/pg) keep the
                # dialect-safe string literal swap instead.
                if (getattr(state.schema, "dialect", "sqlite") or "sqlite") == "sqlite":
                    fixed = _trim_predicate_rewrite(ast, pred, col_c)
                    if fixed:
                        probes.append(ProbeRecord(
                            purpose="apply_value_fix",
                            finding=f"whitespace form mismatch: TRIM({col_c.name}) predicate "
                                    f"rewrite (kept '{literal}', db stores '{matched}')",
                        ))
                        return fixed, (f"whitespace form mismatch: TRIM({table_name}."
                                       f"{col_c.name}) rewrite (db stores '{matched}')")
            fixed = _replace_literal(sql, literal, matched)
            probes.append(ProbeRecord(
                purpose="apply_value_fix",
                finding=f"'{literal}' -> '{matched}' in {table_name}.{col_c.name}",
            ))
            return fixed, f"value mismatch '{literal}' -> '{matched}'"
    return None, None


def _relax_where_probe(state: ReasoningState, sql: str, probes: list[ProbeRecord]) -> tuple[bool, str]:
    """Drop the WHERE clause to see if the FROM/JOIN part yields rows.

    Returns (base_has_rows, finding). base_has_rows=False means VACUOUS at source.
    """
    try:
        ast = sqlglot.parse_one(sql, read=state.schema.dialect)
    except Exception:
        return False, "cannot parse for relaxation probe"
    where = ast.find(exp.Where)
    if where is None:
        return False, "no WHERE to relax"

    where_sql = where.this.sql(dialect=state.schema.dialect)
    where.pop()
    relaxed = ast.sql(dialect=state.schema.dialect, pretty=False)
    ok, rows, err = state.schema.execute_verify_sql(relaxed)
    state.inc_db()
    _log_db(state, "g1_relax_where", relaxed, ok, rows, err)
    probes.append(ProbeRecord(
        purpose="relax_where",
        exec=ExecRecord(sql=relaxed, ok=ok, row_count=len(rows), sample=rows[:5], error=err),
        finding=f"dropped WHERE '{where_sql}': {len(rows)} rows",
    ))
    if not ok:
        return False, f"relaxed query failed: {err}"
    return len(rows) > 0, f"source has {len(rows)} rows without WHERE"


def _join_direction_probe(state: ReasoningState, sql: str, probes: list[ProbeRecord]) -> str | None:
    """Flip INNER JOIN -> LEFT JOIN; if rows appear, the JOIN direction was the cause."""
    try:
        ast = sqlglot.parse_one(sql, read=state.schema.dialect)
    except Exception:
        return None
    joins = list(ast.find_all(exp.Join))
    inner = next((j for j in joins if j.kind == "INNER"), None)
    if inner is None:
        return None
    inner.set("kind", "LEFT")
    flipped = ast.sql(dialect=state.schema.dialect, pretty=False)
    ok, rows, err = state.schema.execute_verify_sql(flipped)
    state.inc_db()
    _log_db(state, "g1_join_direction", flipped, ok, rows, err)
    probes.append(ProbeRecord(
        purpose="join_direction",
        exec=ExecRecord(sql=flipped, ok=ok, row_count=len(rows), sample=rows[:5], error=err),
        finding=f"INNER->LEFT: {len(rows)} rows",
    ))
    if ok and len(rows) > 0:
        return flipped
    return None


def gate_empty(state: ReasoningState, sql: str) -> tuple[GateRecord, str | None]:
    """empty-cause probe: the SQL executes but returns 0 rows — diagnose the cause via probing.

    Returns (gate_record, repaired_sql_or_None).
    """
    ok, rows, err = state.schema.execute_verify_sql(sql)
    state.inc_db()
    exec_rec = ExecRecord(sql=sql, ok=ok, row_count=len(rows), sample=rows[:5], error=err)
    _log_db(state, "g1_exec", sql, ok, rows, err)
    gate = GateRecord(gate="empty_cause_probe", status="EMPTY",
                      finding=f"executes OK but returns 0 rows", exec=exec_rec)

    probes: list[ProbeRecord] = []

    # 1) value mismatch is the cheapest, most common cause
    fixed, finding = _value_fix(state, sql, probes)
    if fixed:
        gate.probes = probes
        gate.fix_applied = fixed
        gate.finding = finding
        gate.status = "PASS"
        ok2, rows2, err2 = state.schema.execute_verify_sql(fixed)
        state.inc_db()
        gate.re_exec = ExecRecord(sql=fixed, ok=ok2, row_count=len(rows2),
                                  sample=rows2[:5], error=err2)
        _log_db(state, "g1_value_fix_re_exec", fixed, ok2, rows2, err2)
        gate.finding = f"{finding}; re-exec: {len(rows2)} rows"
        return gate, fixed if (ok2 and len(rows2) > 0) else None

    # 2) relaxation probe: distinguish VACUOUS (data empty) from FAKE (logic over-strict)
    base_has_rows, relax_finding = _relax_where_probe(state, sql, probes)
    if not base_has_rows:
        gate.probes = probes
        gate.status = "VACUOUS_EMPTY"
        gate.finding = f"{relax_finding}; source has no rows — SQL may be correct (vacuous empty)"
        return gate, None

    # 3) JOIN direction probe: INNER drops rows that LEFT would keep
    flipped = _join_direction_probe(state, sql, probes)
    if flipped is not None:
        gate.probes = probes
        gate.fix_applied = flipped
        gate.status = "PASS"
        gate.finding = "empty caused by INNER JOIN dropping rows; flipped to LEFT JOIN"
        ok2, rows2, err2 = state.schema.execute_verify_sql(flipped)
        state.inc_db()
        gate.re_exec = ExecRecord(sql=flipped, ok=ok2, row_count=len(rows2),
                                  sample=rows2[:5], error=err2)
        _log_db(state, "g1_join_fix_re_exec", flipped, ok2, rows2, err2)
        return gate, flipped

    gate.probes = probes
    gate.finding = (f"source has rows but WHERE filters all; value/JOIN probes found no "
                    f"deterministic fix — hand to semantic layer (G2)")
    return gate, None
