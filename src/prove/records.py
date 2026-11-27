from __future__ import annotations
from dataclasses import dataclass, field
from pydantic import BaseModel, Field
from typing import Optional


class ExecRecord(BaseModel):
    """One SQL execution observation."""
    sql: str
    ok: bool
    row_count: int
    sample: list = Field(default_factory=list)      # up to 5 rows, kept small
    error: Optional[str] = None


class ProbeRecord(BaseModel):
    """One execution-driven probe (relaxation / JOIN direction / value match)."""
    purpose: str                                      # e.g. "relax_where", "join_direction", "value_match"
    exec: Optional[ExecRecord] = None
    finding: str = ""


class DBExecRecord(BaseModel):
    """One DB execution with its purpose."""
    purpose: str                                      # "g0_exec" | "g1_probe" | "check_empty" | ...
    exec: ExecRecord


class GateRecord(BaseModel):
    """One gate in the decision tree (execution probe execute / empty-cause probe empty / semantic review semantic)."""
    gate: str                                         # "execution_probe" | "empty_cause_probe" | "semantic_review"
    status: str                                       # "PASS" | "FAIL" | "EMPTY" | "VACUOUS_EMPTY" | "SKIP"
    finding: str = ""
    error: Optional[str] = None
    exec: Optional[ExecRecord] = None                 # initial execution at this gate
    probes: list[ProbeRecord] = Field(default_factory=list)
    fix_applied: Optional[str] = None                 # what was changed, if any
    re_exec: Optional[ExecRecord] = None


class DiagnosisReport(BaseModel):
    """Full audit trail of one repair attempt."""
    question: str
    candidate_sql: str
    gates: list[GateRecord] = Field(default_factory=list)
    final_state: str = ""                             # COMPLETED | ABSTAINED
    repaired_sql: Optional[str] = None
    llm_calls: int = 0
    db_executions: int = 0
    db_exec_log: list[DBExecRecord] = Field(default_factory=list)


FORBIDDEN_CONTEXT = frozenset({'gold', 'gold_sql', 'sql', 'query', 'difficulty', 'label', 'correct',
                               'gold_corrected', 'final_sql', 'candidate_correct', 'final_correct'})


@dataclass
class ReasoningState:
    question: str
    schema: object
    db_id: str
    diagnosis: DiagnosisReport
    candidate_sql: str
    context: dict = field(default_factory=dict)
    db_executions: int = 0

    def inc_db(self):
        # Logical probe count. Database enforces the physical execution budget.
        self.db_executions += 1
