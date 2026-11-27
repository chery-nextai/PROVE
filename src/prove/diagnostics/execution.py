from __future__ import annotations
from sqlglot import exp
from typing import Optional
import re
import sqlglot
from prove.records import ReasoningState, ExecRecord, GateRecord, ProbeRecord, DBExecRecord


_COLUMN_RE = re.compile(r"no such column:\s*(\S+)", re.IGNORECASE)


_TABLE_RE = re.compile(r"no such table:\s*(\S+)", re.IGNORECASE)


_FUNCTION_RE = re.compile(r"no such function:\s*(\S+)", re.IGNORECASE)


_NUMERIC_RE = re.compile(r"^-?\d+(\.\d+)?$")


def _alias_map(ast) -> dict[str, str]:
    amap: dict[str, str] = {}
    for t in ast.find_all(exp.Table):
        amap[t.name] = t.name
        if t.alias:
            amap[t.alias] = t.name
    return amap


def _find_column_match(schema, table_name: str, col_name: str) -> Optional[str]:
    """Find the exact schema column for a (possibly case-mismatched) col_name.

    Only case-insensitive EXACT match — substring/prefix matching is unsafe: on larger
    schemas 'cat' would wrongly match 'category'. If no exact case-insensitive match,
    we abstain (return None) rather than guess.
    """
    ts = schema.table(table_name)
    if ts is None:
        return None
    lowered = col_name.lower()
    for c in ts.columns:
        if c.name.lower() == lowered:
            return c.name
    return None


def _fix_missing_column(sql: str, schema, ast) -> str | None:
    """Replace a missing column with the schema-correct one, if uniquely resolvable.

    NOTE: the `has_column` guard (case-insensitive) and the case-insensitive
    match below are the same condition, so like _fix_missing_table this only
    normalizes case variants; a truly-missing column cannot be fixed here and
    abstains to the LLM layer.
    """
    for col in ast.find_all(exp.Column):
        ts_name = _alias_map(ast).get(col.table or "") if col.table else None
        if ts_name is None:
            continue
        ts = schema.table(ts_name)
        if ts is None:
            continue
        if ts.has_column(col.name):
            continue
        match = _find_column_match(schema, ts_name, col.name)
        if match is not None:
            old = col.sql(dialect="sqlite")
            new_col = exp.column(match, table=col.table) if col.table else exp.column(match)
            col.replace(new_col)
            return ast.sql(dialect="sqlite", pretty=False)
    return None


def _fix_missing_table(sql: str, schema, ast) -> str | None:
    """Rename candidate tables to the schema-canonical name via AST node rewrite.

    AST rename, never string replace: a substring replace would corrupt e.g. a
    table token inside 'singer_in_concert' or inside a string literal, and would
    only fix the FIRST occurrence anyway.

    NOTE: schema.table() is case-insensitive and SQLite identifiers are
    case-insensitive too, so this only ever normalizes case variants — it cannot
    rescue a truly-missing table name (that path abstains to the LLM layer).
    """
    exact_names = {st.name for st in schema.tables}
    renamed = False
    for t in list(ast.find_all(exp.Table)):
        if t.name in exact_names:  # exact match: nothing to normalize
            continue
        for st in schema.tables:
            if st.name.lower() == t.name.lower():
                t.set("this", exp.to_identifier(st.name))
                renamed = True
                break
    return ast.sql(dialect="sqlite", pretty=False) if renamed else None


def _column_error_column(sql: str, err: str, ast) -> Optional[str]:
    """Return the exact column name SQLite complained about, if it's a 'no such column'."""
    m = _COLUMN_RE.search(err)
    return m.group(1) if m else None


def repair_execution_failure(state: ReasoningState, sql: str, err: str) -> tuple[str | None, list[ProbeRecord]]:
    """Deterministic fixes for an execution failure. Returns (fixed_sql or None, probes)."""
    probes: list[ProbeRecord] = []
    try:
        ast = sqlglot.parse_one(sql, dialect="sqlite")
    except Exception:
        return None, probes

    # 1) missing column — most common, fixable from schema
    bad_col = _column_error_column(sql, err, ast)
    if bad_col:
        fixed = _fix_missing_column(sql, state.schema, ast)
        if fixed:
            probes.append(ProbeRecord(
                purpose="fix_missing_column",
                finding=f"column '{bad_col}' -> schema match",
            ))
            return fixed, probes

    # 2) missing table — fixable if a schema table matches case-insensitively
    m = _TABLE_RE.search(err)
    if m:
        fixed = _fix_missing_table(sql, state.schema, ast)
        if fixed:
            probes.append(ProbeRecord(
                purpose="fix_missing_table",
                finding=f"table '{m.group(1)}' -> schema match",
            ))
            return fixed, probes

    # 3) unknown function — SQLite has no direct replacement; hand to LLM layer
    if _FUNCTION_RE.search(err):
        probes.append(ProbeRecord(
            purpose="detect_unknown_function",
            finding=f"unknown function '{_FUNCTION_RE.search(err).group(1)}' — needs LLM rewrite",
        ))
        return None, probes

    return None, probes


def _resolve_column(state: ReasoningState, col: exp.Column, ast) -> Optional[tuple[str, object]]:
    """Resolve a Column node to (table_name, column_schema); None when ambiguous."""
    amap = _alias_map(ast)
    ts_name = amap.get(col.table) if col.table else None
    if ts_name is None and not col.table:
        # Dedupe by NAME (subqueries repeat the same table node); resolve only when
        # exactly one referenced table has this column — else ambiguous, skip.
        refd = {t.name for t in ast.find_all(exp.Table) if state.schema.table(t.name)}
        candidates = [n for n in refd if _find_column_match(state.schema, n, col.name)]
        if len(candidates) == 1:
            ts_name = candidates[0]
    if ts_name is None or state.schema.table(ts_name) is None:
        return None
    match = _find_column_match(state.schema, ts_name, col.name)
    if match is None:
        return None
    return ts_name, state.schema.table(ts_name).column(match)


def _column_is_numeric_stored(state: ReasoningState, table_name: str, col_name: str,
                              cache: dict) -> bool:
    """Sample the column: TEXT-stored numeric only if most non-null values parse as numbers."""
    key = (table_name, col_name)
    if key in cache:
        return cache[key]
    state.inc_db()
    ok, rows, _ = state.schema.execute_sql(
        f'SELECT "{col_name}" FROM "{table_name}" WHERE "{col_name}" IS NOT NULL LIMIT 20')
    result = False
    if ok and rows:
        vals = [r[0] for r in rows]
        numeric = sum(1 for v in vals if isinstance(v, (int, float))
                      or (isinstance(v, str) and _NUMERIC_RE.match(v.strip())))
        result = numeric / len(vals) >= 0.7
    cache[key] = result
    return result


def _cast_sites(state: ReasoningState, ast) -> list[tuple[object, str]]:
    """(node, kind) pairs needing CAST: TEXT-stored numeric columns used in
    comparisons vs numeric literals, ORDER BY items, or AVG/SUM/MAX/MIN
    (SQLite compares them lexicographically otherwise)."""
    sites: list[tuple[object, str]] = []
    cache: dict = {}

    def _numeric_text(col: exp.Column) -> bool:
        r = _resolve_column(state, col, ast)
        if not r or (r[1].type or "").upper() != "TEXT":
            return False
        return _column_is_numeric_stored(state, r[0], r[1].name, cache)

    for comp in ast.find_all(exp.GT, exp.LT, exp.GTE, exp.LTE):
        for side in (comp.left, comp.right):
            other = comp.right if side is comp.left else comp.left
            if (isinstance(side, exp.Column) and not isinstance(side.parent, exp.Cast)
                    and isinstance(other, exp.Literal) and not other.is_string
                    and _numeric_text(side)):
                sites.append((side, "plain"))
    for ordered in ast.find_all(exp.Ordered):
        if (isinstance(ordered.this, exp.Column) and not isinstance(ordered.this.parent, exp.Cast)
                and _numeric_text(ordered.this)):
            sites.append((ordered.this, "plain"))
    for agg in ast.find_all(exp.Avg, exp.Sum, exp.Max, exp.Min):
        if (isinstance(agg.this, exp.Column) and not isinstance(agg.this.parent, exp.Cast)
                and _numeric_text(agg.this)):
            # AVG/SUM over mixed TEXT: CAST('NA')=0 pollutes the result — CASE-skip
            # non-numeric rows instead (AVG/SUM ignore the resulting NULLs).
            kind = "case" if isinstance(agg, (exp.Avg, exp.Sum)) else "plain"
            sites.append((agg.this, kind))
    return sites


def repair_text_numeric_cast(state: ReasoningState, sql: str) -> tuple[str | None, list[ProbeRecord]]:
    """Deterministic CAST repair for TEXT-stored numeric columns.

    Sampling-guarded: a wrong CAST would break a correct query, so the column's
    actual values must look numeric before we rewrite anything.
    """
    probes: list[ProbeRecord] = []
    try:
        ast = sqlglot.parse_one(sql, dialect="sqlite")
    except Exception:
        return None, probes
    sites = _cast_sites(state, ast)
    if not sites:
        return None, probes
    for node, kind in sites:
        col = node.copy()
        cast = exp.Cast(this=col, to=exp.DataType.build("REAL"))
        if kind == "case":
            # GLOB must also match NEGATIVE numbers: '[0-9]*' rejects '-5', which
            # would silently drop negative rows from AVG/SUM.
            positive = exp.Glob(this=node.copy(), expression=exp.Literal.string("[0-9]*"))
            negative = exp.Glob(this=node.copy(), expression=exp.Literal.string("-[0-9]*"))
            cast = exp.Case(ifs=[exp.If(
                this=exp.Or(this=positive, expression=negative),
                true=cast,
            )])
        node.replace(cast)
    fixed = ast.sql(dialect="sqlite")
    if fixed.strip().lower() == sql.strip().lower():
        return None, probes
    probes.append(ProbeRecord(
        purpose="cast_text_numeric",
        finding=f"TEXT-numeric column compared/ordered without CAST — wrapped {len(sites)} site(s)",
    ))
    return fixed, probes


def gate_execute(state: ReasoningState, sql: str,
                 allow_deterministic: bool = True) -> tuple[GateRecord, str | None]:
    """execution probe: try to execute; if it fails, attempt deterministic repair.

    `allow_deterministic=False` (ablation) skips the schema-based repair and reports
    the failure directly — the caller then falls through to LLM rewrite.

    Returns (gate_record, executable_sql_or_None). The caller loops with the budget.
    """
    allow_deterministic = allow_deterministic and state.schema.dialect == "sqlite"
    ok, rows, err = state.schema.execute_verify_sql(sql)
    exec_rec = ExecRecord(sql=sql, ok=ok, row_count=len(rows), sample=rows[:5], error=err)
    state.inc_db()
    if state.diagnosis is not None:
        state.diagnosis.db_exec_log.append(DBExecRecord(purpose="g0_exec", exec=exec_rec))

    if ok:
        gate = GateRecord(gate="execution_probe", status="PASS",
                          finding=f"executes OK, {len(rows)} rows", exec=exec_rec)
        result_sql = sql
        if allow_deterministic:
            cast_sql, probes = repair_text_numeric_cast(state, sql)
            if cast_sql:
                ok2, rows2, err2 = state.schema.execute_verify_sql(cast_sql)
                state.inc_db()
                gate.re_exec = ExecRecord(sql=cast_sql, ok=ok2, row_count=len(rows2),
                                          sample=rows2[:5], error=err2)
                if state.diagnosis is not None:
                    state.diagnosis.db_exec_log.append(DBExecRecord(
                        purpose="g0_cast_re_exec", exec=gate.re_exec))
                if ok2:
                    gate.fix_applied = cast_sql
                    gate.probes = probes
                    gate.finding = (f"executes OK, {len(rows)} rows; "
                                    f"CAST fix applied for TEXT-numeric columns")
                    result_sql = cast_sql
        return gate, result_sql

    gate = GateRecord(gate="execution_probe", status="FAIL",
                      finding=f"execution failed: {err}", error=err,
                      exec=exec_rec)
    if not allow_deterministic:
        gate.finding = f"deterministic suggestion unavailable for this policy/backend; raw error: {err}"
        return gate, None

    fixed, probes = repair_execution_failure(state, sql, err)
    gate.probes = probes
    if fixed:
        gate.fix_applied = fixed
        ok2, rows2, err2 = state.schema.execute_verify_sql(fixed)
        state.inc_db()
        gate.re_exec = ExecRecord(sql=fixed, ok=ok2, row_count=len(rows2),
                                  sample=rows2[:5], error=err2)
        if state.diagnosis is not None:
            state.diagnosis.db_exec_log.append(DBExecRecord(purpose="g0_fix_re_exec", exec=gate.re_exec))
        if ok2:
            gate.status = "PASS"
            gate.finding = f"repaired execution: OK, {len(rows2)} rows"
            return gate, fixed
        gate.finding = f"repair attempted but still fails: {err2}"
    return gate, None
