import json
import time
from sqlglot.errors import SqlglotError
from prove.contracts import Requirements, Action, action_contract, action_wire_contract
from prove.database import public_result, query
from prove.dialect import dialect_system
from prove.evidence import anchored
from prove.evidence import observe, fact_identity
from prove.models import ModelBudgetExceeded, ModelRequestFailed
from prove.models import structured
from prove.prompts import REQUIRE_SYSTEM, ACTION_SYSTEM
from prove.records import FORBIDDEN_CONTEXT, DiagnosisReport, ReasoningState
from prove.schema import Schema, SchemaMetadataUnavailable
from prove.stages import review_unit


VERSION = 'prove-v1.0'


ARMS = {'full', 'without_requirement_memory', 'without_adaptive_probes',
        'without_semantic_acceptance', 'without_per_change_check', 'without_low_cost_findings'}


def repair(item, db, client, max_rounds=3, arm='full'):
    """One shared budget; later failure never discards an accepted unit."""
    if arm not in ARMS:
        raise ValueError('Unknown PROVE ablation arm')
    proposal_sql = None
    allowed = {'qid', 'db_id', 'question', 'candidate_sql', 'context'}
    if not {'qid', 'db_id', 'question', 'candidate_sql'} <= set(item) or set(item)-allowed:
        raise ValueError('Unexpected repair input fields')
    context = item.get('context', {})
    if not isinstance(context, dict) or any(not isinstance(k, str) or not isinstance(v, str)
            or k.casefold() in FORBIDDEN_CONTEXT for k, v in context.items()):
        raise ValueError('Repair context contains invalid/evaluation fields')
    started = time.monotonic()
    candidate = checkpoint = item['candidate_sql']
    initial = db.execute(candidate)
    trace, observations, feedback = [], [], []
    accepted, attempts, status, failure = 0, 0, 'abstained', {}
    checked = {}
    seen_inspections = set()
    allow_inspect = True
    diagnosis = DiagnosisReport(question=item['question'], candidate_sql=candidate)
    try:
        state = ReasoningState(item['question'], Schema(db, item['db_id']), item['db_id'], diagnosis, candidate, context)
        task = dict(question=state.question, context=context)
        frozen = structured(client, json.dumps(task, ensure_ascii=False), dialect_system(REQUIRE_SYSTEM, state), Requirements)
        if not all(anchored(r.quote, state.question, context) for r in frozen.requirements) and client.max_calls-client.calls >= 3:
            invalid = [r.quote for r in frozen.requirements if not anchored(r.quote, state.question, context)]
            trace.append(dict(stage='requirement_binding_retry', invalid_quotes=invalid))
            frozen = structured(client, json.dumps(dict(task, invalid_quotes=invalid,
                instruction='Regenerate with contiguous exact quotes only.'), ensure_ascii=False),
                dialect_system(REQUIRE_SYSTEM, state), Requirements)
        requirements = [r.model_dump() for r in frozen.requirements]
        trace.append(dict(stage='requirements', requirements=requirements))
        if not all(anchored(r.quote, state.question, context) for r in frozen.requirements):
            status = 'unanchored_requirements'
        else:
            if arm == 'without_requirement_memory':
                requirements = []
            # Each proposal reserves a review call. Inspect-only actions consume the
            # same total budget, so this loop cannot grow without bound.
            while attempts < max_rounds and client.max_calls-client.calls >= 2 and db.max_calls-db.calls >= 2:
                from prove.diagnostics import findings as _findings
                state.candidate_sql = checkpoint
                findings = ('' if arm == 'without_low_cost_findings' else
                            _findings(state, checkpoint, db.execute(checkpoint), trace))
                task.update(schema=state.schema.describe(), requirements=requirements, current_sql=checkpoint,
                    execution=public_result(db.execute(checkpoint)), observations=observations,
                    feedback=feedback[-2:], untrusted_proposal=proposal_sql, diagnostic_findings=findings)
                if state.schema.dialect != 'sqlite':
                    task['dialect'] = state.schema.dialect
                remaining = client.max_calls-client.calls
                adaptive = arm != 'without_adaptive_probes'
                contract = action_wire_contract(remaining, allow_inspect, adaptive)
                task['remaining_calls'] = remaining
                task['allowed_actions'] = ['inspect', 'propose', 'finish'] if remaining > 2 and allow_inspect and adaptive else ['propose', 'finish']
                action_system = ACTION_SYSTEM
                if not adaptive:
                    action_system += ' Additional evidence probes are disabled. Return probes=[]; use available facts or abstain. Do not treat missing evidence as support.'
                response = structured(client, json.dumps(task, ensure_ascii=False), dialect_system(action_system, state), contract)
                if isinstance(response, Action):
                    # Offline legacy replay only; live generation uses the envelope.
                    action = action_contract(remaining, allow_inspect, checkpoint, db.dialect).model_validate(response.model_dump())
                else:
                    wire = response.action
                    action = Action(kind=wire.kind, probes=getattr(wire, 'probes', []), unit=getattr(wire, 'unit', None))
                trace.append(dict(stage='unit_action', action=action.model_dump(), before=checkpoint))
                if action.kind == 'finish':
                    if action.unit is not None:
                        trace.append(dict(stage='ignored_finish_unit', unit=action.unit.model_dump(),
                                          reason='same_as_current_sql', sql_changed=False, correctness_certified=False))
                    if action.probes:
                        for p in action.probes:
                            query(p.sql, db.dialect)
                        trace.append(dict(stage='ignored_finish_probes', probes=[p.model_dump() for p in action.probes], executed=False))
                    # A finish action alone is not a full semantic certification.
                    break
                if action.kind == 'inspect':
                    inspection = json.dumps(dict(before=checkpoint, probes=[dict(sql=p.sql, predicate=p.predicate) for p in action.probes]), sort_keys=True)
                    if inspection in seen_inspections:
                        allow_inspect = False
                        feedback.append(dict(reason='repeated_inspection_without_new_facts', allowed_actions=['propose', 'finish']))
                        trace.append(dict(stage='inspection_stopped', reason='repeated_inspection_without_new_facts'))
                        continue
                    seen_inspections.add(inspection)
                    for p in action.probes:
                        observations.append(observe(db, p, dict(current_sql=checkpoint), observation_id=f'obs{len(observations)}'))
                        trace.append(dict(stage='unit_observation', observation=observations[-1]))
                    continue
                attempts += 1
                unit = action.unit
                if not anchored(unit.requirement_quote, state.question, context):
                    feedback.append(dict(reason='unanchored_unit'))
                    continue
                result = db.execute(unit.sql)
                if result['status'] != 'ok':
                    feedback.append(dict(reason='proposal_execution_unavailable', execution=public_result(result)))
                    continue
                for p in action.probes:
                    observations.append(observe(db, p, dict(before=checkpoint, after=unit.sql), observation_id=f'obs{len(observations)}'))
                    trace.append(dict(stage='unit_observation', observation=observations[-1]))
                key = (query(checkpoint, db.dialect).sql(dialect=db.dialect, normalize=True),
                       query(unit.sql, db.dialect).sql(dialect=db.dialect, normalize=True))
                facts = fact_identity(observations, db.dialect)
                if key in checked and not facts-checked[key]:
                    trace.append(dict(stage='unit_review', reason='repeated_unit_without_new_facts',
                                      before=checkpoint, after=unit.sql))
                    feedback.append(dict(sql=unit.sql, reason='repeated_unit_without_new_facts'))
                    continue
                verdict, reason = review_unit(state, checkpoint, unit, requirements, observations, client, arm)
                trace.append(dict(stage='unit_review', reason=reason, verdict=verdict.model_dump() if verdict else None,
                                  before=checkpoint, after=unit.sql))
                if reason == 'unresolved' and verdict.probes and client.calls < client.max_calls:
                    for p in verdict.probes:
                        observations.append(observe(db, p, dict(before=checkpoint, after=unit.sql), observation_id=f'obs{len(observations)}'))
                        trace.append(dict(stage='unit_observation', observation=observations[-1]))
                    verdict, reason = review_unit(state, checkpoint, unit, requirements, observations, client, arm)
                    trace.append(dict(stage='unit_review_update', reason=reason,
                        verdict=verdict.model_dump() if verdict else None, before=checkpoint, after=unit.sql))
                checked[key] = fact_identity(observations, db.dialect)
                if reason == 'supported':
                    checkpoint = unit.sql
                    accepted += 1
                    status = 'verified' if verdict.complete else 'checkpoint_verified_partial'
                    if arm == 'without_semantic_acceptance':
                        status = 'accepted_without_semantic_check'
                    trace.append(dict(stage='checkpoint', sql=checkpoint, unit=accepted, complete=verdict.complete))
                    proposal_sql = None
                    if verdict.complete:
                        break
                else:
                    feedback.append(dict(sql=unit.sql, reason=reason, review=verdict.model_dump() if verdict else None))
            if status == 'abstained' and client.max_calls-client.calls < 2:
                status = 'budget_exhausted'
    except ModelBudgetExceeded:
        status = 'model_budget_exhausted'
    except (SqlglotError, SchemaMetadataUnavailable) as exc:
        metadata_failure = isinstance(exc, SchemaMetadataUnavailable)
        status = 'infrastructure_error' if metadata_failure else 'sql_parse_error'
        failure = dict(failure_kind='schema_metadata_unavailable' if metadata_failure else 'sql_parse_error',
                       retryable=False)
        trace.append(dict(stage='failure', error_type=type(exc).__name__, **failure))
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        status = 'model_error' if db.available else 'infrastructure_error'
        failure = dict(failure_kind=exc.kind if isinstance(exc, ModelRequestFailed) else 'internal_or_contract_error',
                       retryable=isinstance(exc, ModelRequestFailed) and exc.retryable)
        trace.append(dict(stage='failure', error_type=type(exc).__name__, **failure))
    final_execution = public_result(db.execute(checkpoint)) if db.has_result(checkpoint) else None
    if checkpoint != candidate:
        trace.append(dict(stage='finalize', decision='accept', after=checkpoint,
                          reason='accepted_checkpoint_without_semantic_check' if arm == 'without_semantic_acceptance'
                          else 'last_verified_unit_checkpoint'))
    execution_status = 'completed'
    if status == 'model_error':
        execution_status = ('service_error' if failure.get('failure_kind') in {'http_error', 'transport_error'}
                            else 'protocol_error')
    elif status == 'infrastructure_error':
        execution_status = 'database_error'
    elif status == 'sql_parse_error':
        execution_status = 'protocol_error'
    diagnosis.final_state, diagnosis.repaired_sql = status, checkpoint
    diagnosis.llm_calls, diagnosis.db_executions = client.calls, db.calls
    return dict(**item, **failure, method_version=VERSION+'-'+arm, arm=arm, final_sql=checkpoint, status=status,
        diagnosis=diagnosis.model_dump(),
        trace=trace, verified_units=0 if arm == 'without_semantic_acceptance' else accepted,
        accepted_units=accepted, initial_execution=public_result(initial), final_execution=final_execution,
        repair_decision='adopted' if checkpoint != candidate else 'abstained',
        execution_status=execution_status,
        model_calls=client.calls, db_calls=db.calls, db_cache_hits=db.cache_hits, tokens=dict(client.tokens),
        model_log=getattr(client, 'log', []), usage_missing_calls=getattr(client, 'usage_missing_calls', client.calls),
        seconds=time.monotonic()-started)
