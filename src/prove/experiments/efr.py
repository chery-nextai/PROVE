"""Single-query execution-feedback repair reference; no semantic certification."""
import json
import time

from pydantic import Field

from prove.dialect import dialect_system
from prove.models import ModelBudgetExceeded, ModelRequestFailed
from prove.database import public_result
from prove.models import structured
from prove.records import FORBIDDEN_CONTEXT
from prove.contracts import Contract
from prove.schema import Schema


class Revision(Contract):
    sql: str = Field(min_length=1)


SYSTEM = ('Repair the candidate SQL against the original question, supplied context and database schema. '
          'Correct question interpretation, schema grounding and SQL logic as needed, not only syntax. '
          'Use the execution feedback as observations, not a correctness oracle. '
          'Return one complete read-only SQL query matching the requested contract. '
          'Do not invent task requirements or use gold labels. Preserve unrelated required behavior.')


def repair(item, db, client, max_rounds=3):
    allowed = {'qid', 'db_id', 'question', 'candidate_sql', 'context'}
    if not {'qid', 'db_id', 'question', 'candidate_sql'} <= set(item) or set(item)-allowed:
        raise ValueError('Unexpected repair input fields')
    context = item.get('context', {})
    if not isinstance(context, dict) or any(not isinstance(k, str) or not isinstance(v, str)
            or k.casefold() in FORBIDDEN_CONTEXT for k, v in context.items()):
        raise ValueError('Invalid repair context')
    started = time.monotonic()
    candidate = current = final = item['candidate_sql']
    initial = result = db.execute(candidate)
    trace, failure = [], {}
    status = 'budget_exhausted'
    try:
        schema = Schema(db, item['db_id'])
        for attempt in range(max_rounds):
            if client.calls >= client.max_calls or db.calls >= db.max_calls:
                break
            packet = dict(question=item['question'], context=context, schema=schema.describe(),
                          current_sql=current, execution=public_result(result))
            if db.dialect != 'sqlite':
                packet['dialect'] = db.dialect
            state = type('DialectState', (), {'schema': schema})()
            revision = structured(client, json.dumps(packet, ensure_ascii=False),
                                  dialect_system(SYSTEM, state), Revision)
            current = revision.sql
            result = db.execute(current)
            trace.append(dict(stage='iterative_revision', attempt=attempt+1, sql=current,
                              execution=public_result(result)))
            if result['status'] == 'ok':
                final, status = current, 'execution_only_delivery'
                break
    except ModelBudgetExceeded:
        status = 'budget_exhausted'
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        status = 'model_error' if db.available else 'infrastructure_error'
        failure = dict(failure_kind=exc.kind if isinstance(exc, ModelRequestFailed) else 'internal_or_contract_error',
                       retryable=isinstance(exc, ModelRequestFailed) and exc.retryable)
        trace.append(dict(stage='failure', error_type=type(exc).__name__, **failure))
    execution_status = 'completed'
    if status == 'model_error':
        execution_status = ('service_error' if failure.get('failure_kind') in {'http_error', 'transport_error'}
                            else 'protocol_error')
    elif status == 'infrastructure_error':
        execution_status = 'database_error'
    return dict(**item, **failure, method_version='efr-v1',
        arm='iterative_repair', final_sql=final, status=status, trace=trace, verified_units=0,
        initial_execution=public_result(initial),
        final_execution=public_result(result if final != candidate else initial),
        execution_status=execution_status, repair_decision='adopted' if final != candidate else 'abstained',
        model_calls=client.calls, tokens=dict(client.tokens), model_log=getattr(client, 'log', []),
        usage_missing_calls=getattr(client, 'usage_missing_calls', client.calls),
        db_calls=db.calls, db_cache_hits=db.cache_hits, seconds=time.monotonic()-started)
