"""Paper component replacements. Historical execution-permit plumbing is excluded.

These variants change the method and are not the default PROVE pipeline.
"""
import json
import time
from types import FunctionType, SimpleNamespace

from prove import pipeline as base
from prove.experiments.efr import repair as iterative
from prove.models import ModelBudgetExceeded, ModelRequestFailed
from prove.records import DiagnosisReport, ReasoningState, FORBIDDEN_CONTEXT
from prove.schema import Schema

ARMS = {'full', 'without_task_grounding', 'without_low_cost_findings',
        'without_adaptive_probes', 'execution_only_acceptance',
        'without_incremental_update', 'iterative_repair'}


def validate_item(item):
    allowed = {'qid', 'db_id', 'question', 'candidate_sql', 'context'}
    if not {'qid', 'db_id', 'question', 'candidate_sql'} <= set(item) or set(item)-allowed:
        raise ValueError('Evaluation metadata/unknown fields prohibited in repair input')
    context = item.get('context', {})
    if not isinstance(context, dict) or any(not isinstance(k, str) or not isinstance(v, str)
            or k.casefold() in FORBIDDEN_CONTEXT for k,v in context.items()):
        raise ValueError('Invalid/evaluation context')


def repair(item, db, client, arm='full', max_rounds=3):
    if arm not in ARMS:
        raise ValueError('Unknown ablation policy')
    validate_item(item)
    if arm in {'full','without_low_cost_findings','without_adaptive_probes'}:
        return base.repair(item, db, client, arm=arm, max_rounds=max_rounds)
    if arm == 'iterative_repair':
        return iterative(item, db, client, max_rounds=max_rounds)
    if arm == 'without_task_grounding':
        # Function-local dependency replacement, not a global monkeypatch. The
        # remaining original loop/prompts/contracts are unchanged. No synthetic
        # requirement or exact-quote assertion is invented.
        def structured(model, prompt, system, schema):
            if schema is base.Requirements:
                return SimpleNamespace(requirements=[])
            return base.structured(model, prompt, system, schema)
        namespace = dict(base.repair.__globals__, structured=structured)
        local_repair = FunctionType(base.repair.__code__, namespace,
                                    base.repair.__name__, base.repair.__defaults__)
        result = local_repair(item, db, client, max_rounds=max_rounds)
        result.update(arm=arm, method_version='prove-ablation-v1-'+arm)
        result['trace'].insert(0, dict(stage='task_grounding_disabled', model_call=False))
        return result
    return replacement_loop(item, db, client, arm, max_rounds)


def replacement_loop(item, db, client, arm, max_rounds):
    """Independent-update or execution-only component replacement.

    Independent mode uses original SQL for every diagnosis/review, retains
    evidence/feedback, and delivers the most recent supported proposal.
    Execution-only mode has no semantic complete signal; finish/max proposals/
    budget stop it. It reserves one proposal call, rather than a nonexistent
    reviewer call. This budget-allocation change is part of removing the module.
    """
    from prove.diagnostics import findings as _findings
    started = time.monotonic()
    candidate = current = delivered = item['candidate_sql']
    initial = db.execute(candidate)
    context = item.get('context', {})
    trace, observations, feedback = [], [], []
    accepted = attempts = 0
    status, failure, checked, seen = 'abstained', {}, {}, set()
    allow_inspect = True
    execution_only = arm == 'execution_only_acceptance'
    reserve = 1 if execution_only else 2
    diagnosis = DiagnosisReport(question=item['question'], candidate_sql=candidate)
    try:
        state = ReasoningState(item['question'], Schema(db,item['db_id']), item['db_id'],
                               diagnosis, candidate, context)
        packet = dict(question=state.question, context=context)
        frozen = base.structured(client, json.dumps(packet,ensure_ascii=False),
            base.dialect_system(base.REQUIRE_SYSTEM,state), base.Requirements)
        if not all(base.anchored(r.quote,state.question,context) for r in frozen.requirements) and client.max_calls-client.calls >= 3:
            invalid = [r.quote for r in frozen.requirements if not base.anchored(r.quote,state.question,context)]
            trace.append(dict(stage='requirement_binding_retry',invalid_quotes=invalid))
            frozen = base.structured(client,json.dumps(dict(packet,invalid_quotes=invalid,
                instruction='Regenerate with contiguous exact quotes only.'),ensure_ascii=False),
                base.dialect_system(base.REQUIRE_SYSTEM,state),base.Requirements)
        requirements = [r.model_dump() for r in frozen.requirements]
        trace.append(dict(stage='requirements',requirements=requirements))
        if not all(base.anchored(r.quote,state.question,context) for r in frozen.requirements):
            status = 'unanchored_requirements'
        else:
            while attempts < max_rounds and client.max_calls-client.calls >= reserve and db.max_calls-db.calls >= 2:
                before = current if execution_only else candidate
                state.candidate_sql = before
                execution = db.execute(before)
                findings = _findings(state,before,execution,trace)
                remaining = client.max_calls-client.calls
                wire_remaining = remaining+1 if execution_only else remaining
                allowed = ['inspect','propose','finish'] if wire_remaining>2 and allow_inspect else ['propose','finish']
                packet = dict(question=state.question,context=context,schema=state.schema.describe(),
                    requirements=requirements,current_sql=before,execution=base.public_result(execution),
                    observations=observations,feedback=feedback[-2:],untrusted_proposal=None,
                    diagnostic_findings=findings,remaining_calls=remaining,allowed_actions=allowed)
                system = base.ACTION_SYSTEM
                if execution_only:
                    system = system.replace('the last two calls reserve a proposal and review; do not inspect then.',
                        'the last call reserves a proposal; no semantic reviewer is available; do not inspect then.')
                if state.schema.dialect != 'sqlite':
                    packet['dialect'] = state.schema.dialect
                response = base.structured(client,json.dumps(packet,ensure_ascii=False),
                    base.dialect_system(system,state),base.action_wire_contract(wire_remaining,allow_inspect))
                wire = response.action
                action = base.Action(kind=wire.kind,probes=getattr(wire,'probes',[]),unit=getattr(wire,'unit',None))
                trace.append(dict(stage='unit_action',action=action.model_dump(),before=before))
                if action.kind == 'finish':
                    break
                if action.kind == 'inspect':
                    signature = json.dumps(dict(before=before,probes=[p.model_dump() for p in action.probes]),sort_keys=True)
                    if signature in seen:
                        allow_inspect = False
                        feedback.append(dict(reason='repeated_inspection_without_new_facts'))
                        continue
                    seen.add(signature)
                    for p in action.probes:
                        observations.append(base.observe(db,p,dict(current_sql=before),f'obs{len(observations)}'))
                        trace.append(dict(stage='unit_observation',observation=observations[-1]))
                    continue
                attempts += 1
                unit = action.unit
                if not base.anchored(unit.requirement_quote,state.question,context):
                    feedback.append(dict(reason='unanchored_unit'))
                    continue
                result = db.execute(unit.sql)
                if result['status'] != 'ok':
                    feedback.append(dict(reason='proposal_execution_unavailable',execution=base.public_result(result)))
                    continue
                for p in action.probes:
                    observations.append(base.observe(db,p,dict(before=before,after=unit.sql),f'obs{len(observations)}'))
                    trace.append(dict(stage='unit_observation',observation=observations[-1]))
                if execution_only:
                    reason, complete = 'execution_ok', False
                    trace.append(dict(stage='execution_acceptance',reason=reason,before=before,after=unit.sql,
                                      semantic_review=False,semantic_complete=None))
                else:
                    key = (base.query(before,db.dialect).sql(dialect=db.dialect,normalize=True),
                           base.query(unit.sql,db.dialect).sql(dialect=db.dialect,normalize=True))
                    facts = base.fact_identity(observations,db.dialect)
                    if key in checked and not facts-checked[key]:
                        feedback.append(dict(reason='repeated_unit_without_new_facts',sql=unit.sql))
                        continue
                    verdict, reason = base.review_unit(state,before,unit,requirements,observations,client)
                    trace.append(dict(stage='unit_review',reason=reason,verdict=verdict.model_dump() if verdict else None,
                                      before=before,after=unit.sql))
                    if reason == 'unresolved' and verdict.probes and client.calls < client.max_calls:
                        for p in verdict.probes:
                            observations.append(base.observe(db,p,dict(before=before,after=unit.sql),f'obs{len(observations)}'))
                            trace.append(dict(stage='unit_observation',observation=observations[-1]))
                        verdict, reason = base.review_unit(state,before,unit,requirements,observations,client)
                        trace.append(dict(stage='unit_review_update',reason=reason,verdict=verdict.model_dump() if verdict else None,
                                          before=before,after=unit.sql))
                    checked[key] = base.fact_identity(observations,db.dialect)
                    complete = bool(verdict.complete) if verdict else False
                if reason in {'supported','execution_ok'}:
                    delivered = unit.sql
                    accepted += 1
                    if execution_only:
                        current = unit.sql
                        status = 'accepted_execution_only'
                    else:
                        status = 'verified' if complete else 'checkpoint_verified_partial'
                    trace.append(dict(stage='checkpoint',sql=delivered,unit=accepted,complete=complete,
                                      semantic_review=not execution_only))
                    if complete:
                        break
                else:
                    feedback.append(dict(sql=unit.sql,reason=reason,
                                         review=verdict.model_dump() if verdict else None))
            if status == 'abstained' and client.max_calls-client.calls < reserve:
                status = 'budget_exhausted'
    except ModelBudgetExceeded:
        status = 'model_budget_exhausted'
    except (OSError,RuntimeError,ValueError,KeyError,TypeError) as exc:
        status = 'model_error' if db.available else 'infrastructure_error'
        failure = dict(failure_kind=exc.kind if isinstance(exc,ModelRequestFailed) else 'internal_or_contract_error',
                       retryable=isinstance(exc,ModelRequestFailed) and exc.retryable)
        trace.append(dict(stage='failure',error_type=type(exc).__name__,**failure))
    final_execution = base.public_result(db.execute(delivered)) if db.has_result(delivered) else None
    trace.append(dict(stage='finalize',after=delivered,reason='last_execution_accepted' if execution_only else 'last_supported_independent_proposal'))
    diagnosis.final_state, diagnosis.repaired_sql = status, delivered
    diagnosis.llm_calls, diagnosis.db_executions = client.calls, db.calls
    return dict(**item,**failure,arm=arm,method_version='prove-ablation-v1-'+arm,
        final_sql=delivered,status=status,trace=trace,diagnosis=diagnosis.model_dump(),
        accepted_units=accepted,verified_units=0 if execution_only else accepted,
        initial_execution=base.public_result(initial),final_execution=final_execution,
        repair_decision='adopted' if delivered != candidate else 'abstained',
        execution_status='completed' if not failure else 'protocol_or_service_error',
        model_calls=client.calls,db_calls=db.calls,db_cache_hits=db.cache_hits,tokens=dict(client.tokens),
        model_log=getattr(client,'log',[]),usage_missing_calls=getattr(client,'usage_missing_calls',client.calls),
        seconds=time.monotonic()-started)
