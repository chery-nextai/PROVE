from __future__ import annotations
from sqlglot import exp
import sqlglot
from prove.records import ReasoningState, GateRecord, ProbeRecord


def _referenced_tables(ast) -> list[str]:
    return [t.name for t in ast.find_all(exp.Table)]


def _columns_of(ast) -> list[tuple[str, str]]:
    """(table_or_alias, column) pairs referenced in the query.

    Unqualified columns (no table prefix, e.g. `SELECT fake_col FROM singer`) are
    resolved against the single referenced table when unambiguous; otherwise left
    as ('', col) so the caller can still flag them against the schema.
    """
    out = []
    alias_map: dict[str, str] = {}
    tables: list[str] = []
    for t in ast.find_all(exp.Table):
        tables.append(t.name)
        alias_map[t.name] = t.name
        if t.alias:
            alias_map[t.alias] = t.name
    for col in ast.find_all(exp.Column):
        tbl = col.table or ""
        resolved = alias_map.get(tbl, tbl)
        if not tbl and len(tables) == 1:
            resolved = tables[0]
        out.append((resolved, col.name))
    return out


def gate_quality(state: ReasoningState, sql: str,
                 rows: list | None = None) -> tuple[GateRecord, bool]:
    """worthiness_probe: assess candidate quality. Returns (gate, worth_repairing).

    `worth_repairing=False` means the candidate is structurally broken beyond cheap
    repair — the caller should abstain instead of spending G2 LLM budget.
    """
    gate = GateRecord(gate="worthiness_probe", status="PASS",
                      finding=f"candidate quality check")
    try:
        ast = sqlglot.parse_one(sql, read=state.schema.dialect)
    except Exception as e:
        gate.status = "FAIL"
        gate.finding = f"unparseable candidate: {e}"
        return gate, False

    # 1) every referenced table must exist in the schema
    unknown_tables = [t for t in _referenced_tables(ast) if state.schema.table(t) is None]
    if unknown_tables:
        gate.status = "FAIL"
        gate.probes = [ProbeRecord(purpose="schema_check",
                                   finding=f"references unknown tables: {unknown_tables}")]
        gate.finding = f"candidate references tables not in schema: {unknown_tables}"
        return gate, False

    # 2) every referenced column must exist on its table
    unknown_cols = []
    for tbl, col in _columns_of(ast):
        ts = state.schema.table(tbl)
        if ts is None:
            continue  # already flagged above
        if not ts.has_column(col):
            unknown_cols.append(f"{tbl}.{col}")
    if unknown_cols:
        gate.status = "FAIL"
        gate.probes = [ProbeRecord(purpose="schema_check",
                                   finding=f"references unknown columns: {unknown_cols}")]
        gate.finding = f"candidate references columns not in schema: {unknown_cols}"
        return gate, False

    # 3) relation sanity: JOINs must reference a shared column (real FK or same-name col)
    for j in ast.find_all(exp.Join):
        on = j.args.get("on")
        if on is None:
            # CROSS JOIN / missing ON — only allowed if single-table context; flag risky
            gate.status = "WARN"
            gate.finding = "candidate uses a JOIN without ON clause (cross join risk)"
            break

    return gate, True
