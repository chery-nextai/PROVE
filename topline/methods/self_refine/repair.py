"""SQL task adaptation, not an upstream Text-to-SQL implementation.

Same model supplies feedback and refinement. No probes, requirement extraction,
proposal auditor, or gold input. Executability is an explicitly added guard.
"""
import json
import time
from typing import Literal

from pydantic import Field
from prove.contracts import Contract
from prove.database import public_result
from prove.models import ModelBudgetExceeded, ModelRequestFailed, structured
from prove.records import FORBIDDEN_CONTEXT

VERSION = 'self-refine-sql-adaptation-v1'

FEEDBACK_SYSTEM = (
    'Give actionable self-feedback on the current SQL for the original question and allowed context. '
    'Use the database schema and recorded execution as observations; execution success is not proof '
    'of answering the question. Identify concrete errors and explain how to improve the SQL. '
    'Return KEEP with no issues if no revision is needed; otherwise return REVISE and the issues. '
    'Do not invent requirements. Return the requested JSON contract.')
REFINE_SYSTEM = (
    'Improve the current SQL using your preceding self-feedback and history. Return a complete '
    'read-only SQL query in the stated dialect that answers the question and allowed context. '
    'Preserve other required behavior. Return the requested JSON contract.')


class Feedback(Contract):
    verdict: Literal['KEEP', 'REVISE']
    issues: list[str] = Field(max_length=5)


class Revision(Contract):
    sql: str = Field(min_length=1)


def repair(item, db, client, max_rounds=3):
    """Run bounded feedback/refinement; return latest executable checkpoint.

    Schema acquisition uses db.schema(), so it consumes the shared DB budget.
    All model retries are inside the supplied Client's actual-request budget.
    """
    required = {'qid', 'db_id', 'question', 'candidate_sql'}
    if not required <= item.keys() or set(item)-required-{'context'}:
        raise ValueError('Unexpected repair input fields')
    context = item.get('context', {})
    if not isinstance(context, dict) or any(not isinstance(k, str) or not isinstance(v, str)
            or k.casefold() in FORBIDDEN_CONTEXT for k, v in context.items()):
        raise ValueError('Invalid repair context')
    if type(max_rounds) is not int or max_rounds < 1:
        raise ValueError('max_rounds must be positive')
    started = time.monotonic()
    candidate = current = item['candidate_sql']
    initial = execution = db.execute(candidate)
    trace, history, failure = [], [], {}
    accepted = 0
    status = 'budget_exhausted'
    stage = 'schema'
    try:
        if not db.available:
            status = 'infrastructure_error'
        elif initial['status'] not in {'ok', 'error', 'rejected'}:
            status = initial['status']
        elif db.calls >= db.max_calls:
            status = 'budget_exhausted'
        else:
            schema = db.schema()
            stage = 'model'
            for attempt in range(1, max_rounds+1):
                if client.calls >= client.max_calls:
                    break
                packet = dict(question=item['question'], context=context, dialect=db.dialect,
                    schema=schema, current_sql=current, execution=public_result(execution), history=history)
                feedback = structured(client, json.dumps(packet, ensure_ascii=False), FEEDBACK_SYSTEM, Feedback)
                trace.append(dict(stage='self_feedback', attempt=attempt, **feedback.model_dump()))
                if feedback.verdict == 'KEEP':
                    status = 'self_assessed_keep'
                    break
                if client.calls >= client.max_calls or db.calls >= db.max_calls:
                    trace.append(dict(stage='stop', reason='insufficient_refinement_budget'))
                    break
                revision = structured(client, json.dumps(dict(**packet, feedback=feedback.model_dump()),
                    ensure_ascii=False), REFINE_SYSTEM, Revision)
                proposed = db.execute(revision.sql)
                adopted = proposed['status'] == 'ok'
                trace.append(dict(stage='refinement', attempt=attempt, sql=revision.sql,
                                  execution=public_result(proposed), adopted=adopted,
                                  acceptance='executability_only'))
                history.append(dict(sql=current, feedback=feedback.model_dump(), proposed_sql=revision.sql,
                                    execution=public_result(proposed), adopted=adopted))
                if adopted:
                    current, execution = revision.sql, proposed
                    accepted += 1
                elif proposed['status'] not in {'error', 'rejected'}:
                    status = proposed['status']
                    break
            else:
                status = 'round_limit'
    except ModelBudgetExceeded:
        status = 'budget_exhausted'
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        status = 'infrastructure_error' if stage == 'schema' or not db.available else 'model_error'
        failure = dict(failure_kind=exc.kind if isinstance(exc, ModelRequestFailed)
            else 'internal_or_contract_error', retryable=isinstance(exc, ModelRequestFailed) and exc.retryable)
        trace.append(dict(stage='failure', error_type=type(exc).__name__, **failure))
    execution_status = ('database_error' if status == 'infrastructure_error' else
        'service_error' if status == 'model_error' and failure.get('failure_kind') in {'transport_error', 'http_error'}
        else 'protocol_error' if status == 'model_error' else 'completed')
    return dict(**item, **failure, method_version=VERSION, arm='self_refine', final_sql=current,
        status=status, execution_status=execution_status,
        repair_decision='adopted' if current != candidate else 'abstained',
        accepted_units=accepted, verified_units=0, trace=trace,
        initial_execution=public_result(initial), final_execution=public_result(execution),
        model_calls=client.calls, tokens=dict(client.tokens), model_log=getattr(client, 'log', []),
        usage_missing_calls=getattr(client, 'usage_missing_calls', client.calls),
        db_calls=db.calls, db_cache_hits=db.cache_hits, seconds=time.monotonic()-started)
