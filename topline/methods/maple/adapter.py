"""Single-pass MapleDoctor rule/LLM pipeline under explicit shared budgets.

This is an audited fixed-candidate adaptation, not an original-result rerun.
See README for changed interfaces, setup costs and resource qualification.
"""
import re
import sqlite3
import time
from typing import Dict, List, Tuple

import sqlglot

from prove.models import ModelBudgetExceeded
from prove.database import public_result
from topline.common import ask_text

from prove.records import DiagnosisReport, FORBIDDEN_CONTEXT
from .retrieval import RetrievalUnavailable

from topline.methods.maple.prompts import (
    BASE_PROMPT, COT_PROMPT, HINT, SQL_RESULT_PROMPT,
)
from topline.methods.maple.syntax import (
    Arith_Ops_Repairer, Date_Function_Hallucination_Repairer,
    Misc_Execution_Failure_Repairer,
)
from topline.methods.maple.no_such_column import No_Such_Column_Repairer
from topline.methods.maple.logic import (
    Div_Cast_Repairer, Equal_Repairer, Null_Value_Repairer, Suspicious_Repairer,
    Subquery_MINMAX_Repairer, Output_Format_Hallucination_Repairer, Order_Select_Repairer,
)
from topline.methods.maple.convention import (
    Comparison_Repairer, Date_Time_Format_Repairer, Inconsistent_Condition_Repairer,
    Inconsistent_IN_Repairer, Inconsistent_Join_Repairer,
)
from topline.methods.maple.support import (
    DBs, SQL, SQLite_Dialects, get_or_create_db,
)

VERSION = 'mapledoctor-budgeted-adaptation-v1'


# ------------------------------------------------------------------ LLM ---
def parse_sql_from_string(input_string):
    sql_patterns = [r'```sql(.*?)```', r'```(.*?)```']
    all_sqls = []
    for sql_pattern in sql_patterns:
        for match in re.finditer(sql_pattern, input_string, re.DOTALL):
            all_sqls.append(match.group(1).strip())

        if all_sqls:
            return all_sqls[-1]
        else:
            ...
    return "error: No SQL found in the input string"


class LLM_Repairer:
    """Upstream LLM_Repairer with the gpt_request boundary replaced by the comparison harness
    raw-text transport (one request per attempt, subject to shared budgets)."""

    def __init__(self, enable: bool = False, llm_caller=None):
        self.enable: bool = enable
        self.llm_caller = llm_caller
        self.llm_failure = 0
        self.llm_call = 0

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres) -> bool:
        if sql.repair_prompt:
            return True
        return False

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres):
        raise NotImplementedError

    def repair_with_gpt(self, sql: SQL) -> Tuple[SQL, Dict]:
        before = sql.statement
        self.llm_call += 1
        db = DBs[sql.db_id]
        prompt = BASE_PROMPT.format(
            query=sql.question,
            evidence=sql.evidence,
            desc_str=db.schema_prompt,
            fk_str=db.fk_prompt,
            sql_statement=sql.statement
        )

        try:
            query_result = sql.execute(10)
        except BaseException as be:
            query_result = str(be)

        prompt += SQL_RESULT_PROMPT.format(query_result=query_result)
        if len(sql.repair_prompt) >= 2:
            ...

        final_prompt = prompt
        if sql.repair_prompt:
            error_prompt = ('\n\n' + '='*30 + '\n\n').join(sql.repair_prompt)
            final_prompt += HINT.format(hint_msg=error_prompt)
        final_prompt += COT_PROMPT

        if self.enable:
            print(final_prompt)
            return sql, {}    # debugging

        llm_response = self.llm_caller(final_prompt)
        gpt_repaired_sql = parse_sql_from_string(llm_response)

        if 'error' in gpt_repaired_sql:
            self.llm_failure += 1

        sql.repair_prompt.clear()    # clear repair_prompt after call llm

        try:
            parsed_repaired_sql = sqlglot.parse_one(gpt_repaired_sql, read='sqlite')
            gpt_repaired_sql = parsed_repaired_sql.sql(dialect=SQLite_Dialects, comments=False)
        except BaseException:
            pass

        sql.update(gpt_repaired_sql, "syntax_GPT", None)

        return sql, {}


# -------------------------------------------------------- orchestration ---
class MapleRepair:
    """Upstream MapleRepair orchestration, verbatim."""

    def __init__(self, llm_caller=None, LLM_enable: bool = True):
        ### execution failure repairer
        self.nscr = No_Such_Column_Repairer()
        self.aor = Arith_Ops_Repairer()
        self.fhr = Date_Function_Hallucination_Repairer()
        self.mefr = Misc_Execution_Failure_Repairer()

        ### logic error repairer
        self.dcr = Div_Cast_Repairer()
        self.er = Equal_Repairer()
        self.nvr = Null_Value_Repairer()

        ### convenion error repairer
        self.dtfr = Date_Time_Format_Repairer()
        self.cr = Comparison_Repairer()
        self.iir = Inconsistent_IN_Repairer()
        self.ijr = Inconsistent_Join_Repairer()
        self.icr = Inconsistent_Condition_Repairer()

        ### semantic error repairer
        self.susr = Suspicious_Repairer()

        ### output aligner
        self.smr = Subquery_MINMAX_Repairer()
        self.ofhr = Output_Format_Hallucination_Repairer()
        self.osr = Order_Select_Repairer()

        ### LLM repairer
        self.llm = LLM_Repairer(enable=LLM_enable, llm_caller=llm_caller)

        self.syntax_repairers = [self.aor, self.fhr, self.nscr, self.mefr]
        self.logic_repairers = [self.dcr, self.nvr, self.er]
        self.convention_repairers = [self.dtfr, self.icr, self.ijr, self.cr, self.iir]

        self.semantic_repairers = [self.susr]
        self.output_aligners = [self.smr, self.ofhr, self.osr]

        self.resolved_exception: Dict[str, list] = {}

        # harness observation handle (set by repair(); upstream keeps no such handle)
        self.last_sql: SQL = None

    def syntax_repair(self, sql: SQL, gold_sql: str, db_id: str, origin_res) -> Tuple[SQL, int]:
        res = origin_res
        for repairer in self.syntax_repairers:
            # exception must be catched here
            # or sql query will not be repaired
            # by other repairer!
            try:
                if repairer.detect(sql, gold_sql, db_id, res):
                    sql, res = repairer.repair(sql, gold_sql, db_id, res)
                    assert sql is not None
            except BaseException as be:
                if type(be).__name__ not in self.resolved_exception:
                    self.resolved_exception[type(be).__name__] = []
                self.resolved_exception[type(be).__name__].append((sql.question_id, str(be)))
        return sql, res

    def logic_repair(self, sql: SQL, gold_sql: str, db_id: str, origin_res) -> Tuple[SQL, int]:
        """
        Detect and repair logic errors. Repairing Logic errors does not need LLMs.
        """
        res = origin_res
        for repairer in self.logic_repairers:
            if repairer.detect(sql, gold_sql, db_id, res):
                sql, res = repairer.repair(sql, gold_sql, db_id, res)
            assert sql is not None
        return sql, res

    def convention_repair(self, sql: SQL, gold_sql: str, db_id: str, origin_res) -> Tuple[SQL, int]:
        """
        Detect and repair convention errors.
        """
        res = origin_res
        for repairer in self.convention_repairers:
            if repairer.detect(sql, gold_sql, db_id, res):
                sql, res = repairer.repair(sql, gold_sql, db_id, res)
                assert sql is not None
        return sql, res

    def semantic_repair(self, sql: SQL, gold_sql: str, db_id: str, origin_res) -> Tuple[SQL, int]:
        """
        Inspect and repair suspicious semantic results.
        """
        res = origin_res
        for repairer in self.semantic_repairers:
            if repairer.detect(sql, gold_sql, db_id, res):
                sql, res = repairer.repair(sql, gold_sql, db_id, res)
                assert sql is not None
        return sql, res

    def output_align(self, sql: SQL, gold_sql: str, db_id: str, origin_res) -> Tuple[SQL, int]:
        res = origin_res
        for aligner in self.output_aligners:
            if aligner.detect(sql, gold_sql, db_id, res):
                sql, res = aligner.repair(sql, gold_sql, db_id, res)
                assert sql is not None
        return sql, res

    def repair(self, sql_statement: str, db_id: str, gold_sql: str = None, origin_res=None,
               question_id: int = None, question: str = None, evidence: str = None) -> str:
        """
        Run the public diagnosis and repair interface.
        """
        sql = SQL(sql=sql_statement, db_id=db_id, gold_sql=gold_sql, question=question,
                  evidence=evidence, question_id=question_id)

        repaired_sql, res = self.syntax_repair(sql, gold_sql, db_id, origin_res)

        assert repaired_sql is not None

        if not repaired_sql.executable:
            assert repaired_sql.repair_prompt, "Unprocessed Excution Failure without repair prompt!"

        if self.llm.detect(repaired_sql, gold_sql, db_id, res):
            repaired_sql, usage = self.llm.repair_with_gpt(repaired_sql)

        if repaired_sql.executable == False:
            # for those can't repaired, return it without modification.
            self.last_sql = repaired_sql
            return sql_statement

        repaired_sql, res = self.logic_repair(repaired_sql, gold_sql, db_id, res)

        repaired_sql, res = self.convention_repair(repaired_sql, gold_sql, db_id, res)

        repaired_sql, res = self.semantic_repair(repaired_sql, gold_sql, db_id, res)

        repaired_sql, res = self.output_align(repaired_sql, gold_sql, db_id, res)

        if self.llm.detect(repaired_sql, gold_sql, db_id, res):
            repaired_sql, usage = self.llm.repair_with_gpt(repaired_sql)
            # if not repaired_sql.executable:
            #     repaired_sql, res = self.syntax_repair(repaired_sql, gold_sql, db_id, origin_res)

        self.last_sql = repaired_sql
        return repaired_sql.statement


# -------------------------------------------------------- harness entry ---
def _get_pipeline(client):
    # Recreate mutable rules/client binding for every question.
    pipeline = MapleRepair(LLM_enable=False)
    def llm_caller(prompt):
        # Upstream gpt_request supplies exactly one user message and no system.
        return ask_text(client, [{'role': 'user', 'content': prompt}])
    pipeline.llm.llm_caller = llm_caller
    return pipeline


def preflight(db_id, db, retrieval):
    """Check complete value retrieval before any paid task is dispatched."""
    from prove.data import sha256
    if retrieval is None:raise RetrievalUnavailable('An explicit Maple retrieval provider is required')
    before=sha256(db.path)
    mapledb=get_or_create_db(db_id,db,retrieval)
    retrieval.validate_schema(db_id,mapledb.schema)
    retrieval.validate(db_id)
    after=sha256(db.path)
    if before!=after:raise RuntimeError('Maple setup database changed')
    return dict(database_sha256=before,setup_db_calls=getattr(db,'maple_setup_calls',0),setup_seconds=getattr(db,'maple_setup_seconds',0),setup_log=getattr(db,'maple_setup_log',[]),eligible_value_columns=sum(bool(info.get('distinct_val')) for columns in mapledb.schema.values() for info in columns.values()),retrieval_ready=True)


def make_repair(retrieval):
    def run(item, db, client, **kwargs):
        return repair(item, db, client, retrieval=retrieval, **kwargs)
    return run

def repair(item, db, client, max_rounds=3, *, retrieval=None):
    """Comparison harness entry. max_rounds exists for signature parity: the
    MapleRepair pipeline has a single fixed pass (at most two LLM trigger points)."""
    required = {'qid', 'db_id', 'question', 'candidate_sql'}
    if not required <= set(item) or set(item) - required - {'context'}:
        raise ValueError('Unexpected repair input fields')
    context = item.get('context', {})
    if not isinstance(context, dict) or any(not isinstance(key, str) or not isinstance(value, str)
                                           for key, value in context.items()):
        raise ValueError('Repair context must map string names to text')
    if any(key.casefold() in FORBIDDEN_CONTEXT for key in context):
        raise ValueError('Repair context contains evaluation metadata')
    if db.dialect != 'sqlite':
        raise ValueError('Maple adaptation currently supports SQLite only')
    if retrieval is None:
        raise RuntimeError('Maple requires an explicit retrieval provider; empty retrieval is not a complete baseline')
    from .retrieval import CaseRetrieval
    retrieval = CaseRetrieval(retrieval)
    started = time.monotonic()
    candidate = item['candidate_sql']
    final = candidate
    trace = []
    initial = db.execute(candidate)
    diagnosis = DiagnosisReport(question=item['question'], candidate_sql=candidate)
    status = 'completed'
    try:
        # One-time schema mining per db-file identity; repair-time probes inside the
        # pipeline all go through the comparison harness wrapper and count toward db_calls.
        mapledb = get_or_create_db(item['db_id'], db, retrieval)
        retrieval.validate_schema(item['db_id'],mapledb.schema)
        retrieval.validate(item['db_id'])
        pipeline = _get_pipeline(client)
        # Upstream keeps llm_call / resolved_exception as process-lifetime state
        # (one pipeline per run); the trace reports the per-case delta.
        llm_calls_before = pipeline.llm.llm_call
        resolved_lens = {name: len(entries)
                         for name, entries in pipeline.resolved_exception.items()}
        final = pipeline.repair(
            sql_statement=candidate, db_id=item['db_id'], gold_sql=None, origin_res=None,
            question_id=item['qid'], question=item['question'],
            evidence=context.get('evidence', ''))
        last = pipeline.last_sql
        trace.append(dict(stage='maplerepair', final_sql=final,
                          executable=bool(last.executable) if last is not None else None,
                          llm_calls=pipeline.llm.llm_call - llm_calls_before,
                          repairer_log=[{'before': e['before'], 'after': e['after'],
                                         'repairer': e['repairer'], 'errmsg': e['errmsg']}
                                        for e in (last.repairer_log if last is not None else [])],
                          resolved_exceptions={name: entries[-1] for name, entries
                                               in pipeline.resolved_exception.items()
                                               if len(entries) > resolved_lens.get(name, 0)}))
    except RetrievalUnavailable:
        raise
    except ModelBudgetExceeded:
        status = 'model_budget_exhausted'
    # AssertionError = upstream pipeline invariant (unhandled execution failure
    # without a repair prompt); recorded instead of propagating to the runner.
    # OperationalError: upstream's convention repairers re-raise probe execution
    # errors verbatim ("except BaseException: raise"), so the case pipeline
    # fails; per-case probe budget exhaustion (budget_exhausted) surfaces through
    # the same error type. Recorded instead of propagating to the runner.
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, StopIteration,
            AssertionError, sqlite3.OperationalError) as exc:
        status = 'infrastructure_error' if not db.path.is_file() else 'model_error'
        trace.append(dict(stage='failure', error_type=type(exc).__name__))
    if status == 'completed' and not db.has_result(final):
        status = 'no_executable_output'
    if final != candidate:
        trace.append(dict(stage='finalize', decision='accept', after=final,
                          reason='maplerepair_pipeline_output'))
    final_execution = public_result(db.execute(final)) if db.has_result(final) else None
    diagnosis.final_state, diagnosis.repaired_sql = status, final
    diagnosis.llm_calls, diagnosis.db_executions = client.calls, db.calls
    return {**item, 'method_version': VERSION, 'final_sql': final, 'status': status, 'trace': trace,
            'diagnosis': diagnosis.model_dump(), 'initial_execution': public_result(initial),
            'final_execution': final_execution, 'db_calls': db.calls, 'db_cache_hits': db.cache_hits,
            'setup_db_calls': getattr(db,'maple_setup_calls',0),
            'setup_seconds': getattr(db,'maple_setup_seconds',0),
            'setup_log':getattr(db,'maple_setup_log',[]),
            'retrieval_calls': retrieval.calls, 'baseline_qualification':'budgeted_adaptation',
            'execution_status':'completed' if status in {'completed','no_executable_output'} else 'protocol_error',
            'repair_decision':'adopted' if final!=candidate else 'abstained',
            'model_calls': client.calls, 'tokens': dict(client.tokens),
            'usage_missing_calls': getattr(client, 'usage_missing_calls', client.calls),
            'model_log': getattr(client, 'log', []), 'seconds': time.monotonic()-started}
