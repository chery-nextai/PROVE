"""Official PV-SQL probe/verify/repair stages on a frozen external candidate.

The upstream generation call is deliberately omitted. We do not add PROVE's
semantic reviewer, acceptance gate or checkpoint policy to this baseline.
"""
import time

from prove.models import ModelBudgetExceeded, ModelRequestFailed
from prove.records import FORBIDDEN_CONTEXT
from topline.common import ask_text
from .environment import BudgetEnvironment, DatabaseUnavailable
from .upstream.pvsql import pv_sql as source

VERSION='pv-sql-fixed-candidate-9f2bcd9-v1'


def _validate(item):
    required={'qid','db_id','question','candidate_sql'}
    if not required <= item.keys() or item.keys()-required-{'context'}:
        raise ValueError('Unexpected repair input fields')
    context=item.get('context',{})
    if not isinstance(context,dict) or any(not isinstance(k,str) or not isinstance(v,str) or k.casefold() in FORBIDDEN_CONTEXT for k,v in context.items()):
        raise ValueError('Invalid/evaluation context')
    return context


def repair(item, db, client, max_rounds=3, *, max_probes=5):
    """Keep upstream probe cap=5; repair cap follows the shared round limit.

    A common 6-call cap can exhaust calls during grounding. This is reported,
    never silently relieved by shrinking probes or borrowing a review budget.
    Upstream's last repair is returned even if the loop ends before validating
    it; no executable-output or PROVE-review gate is added here.
    """
    context=_validate(item)
    if type(max_probes) is not int or max_probes<0 or type(max_rounds) is not int or max_rounds<0:
        raise ValueError('PV-SQL stage limits must be nonnegative integers')
    started=time.monotonic()
    current=item['candidate_sql']
    env=BudgetEnvironment(db)
    trace=[];history=[];constraints={};grounding=None;issues=[]
    status='completed';failure=None;retryable=False;validation_passed=False
    evidence=context.get('evidence','')
    try:
        def llm(messages,temperature=0):
            return ask_text(client,messages)
        grounding=source._ground(item['question'],env,llm,evidence=evidence,max_probes=max_probes)
        trace.append(dict(stage='grounding',probes=grounding.probes,relevant_columns=grounding.relevant_columns,value_mappings=grounding.value_mappings))
        constraints=source._extract_constraints(item['question'],evidence)
        trace.append(dict(stage='constraints',constraints=constraints))
        previous=current
        repair_count=0
        while repair_count<max_rounds:
            issues=source._violations(current,constraints)
            explain_error=env.explain_err(current)
            if explain_error:issues.append(f'EXPLAIN failed: {explain_error}')
            _,_,execution_error=env.execute(source._maybe_limit_one(current))
            if execution_error:issues.append(f'Execution error: {execution_error}')
            trace.append(dict(stage='validation',attempt=repair_count,sql=current,issues=list(issues),explain_error=explain_error))
            if not issues:
                validation_passed=True
                break
            if repair_count>0 and current.strip()==previous.strip():
                trace.append(dict(stage='stop',reason='upstream_unchanged_repair'))
                break
            previous=current
            repair_count+=1
            current=source._repair_sql(question=item['question'],env=env,llm=llm,grounding=grounding,constraints=constraints,evidence=evidence,bad_sql=current,issues=issues,explain_err=explain_error,repair_history=history)
            history.append(current)
            trace.append(dict(stage='repair',attempt=repair_count,sql=current))
    except ModelBudgetExceeded:
        status='budget_exhausted';failure='model_budget_exhausted'
    except ModelRequestFailed as exc:
        status='model_error';failure=exc.kind;retryable=exc.retryable
    except DatabaseUnavailable as exc:
        status='database_budget_exhausted' if exc.status=='budget_exhausted' else 'infrastructure_error'
        failure=exc.status
    changed=current!=item['candidate_sql']
    result=dict(**item,version=VERSION,method='pv_sql',adaptation='fixed_external_candidate_skip_generation',final_sql=current,status=status,
        execution_status='completed' if failure is None else failure,repair_decision='adopted' if changed else 'unchanged',
        accepted_units=sum(a!=b for a,b in zip([item['candidate_sql']]+history,history)),verified_units=0,
        pv_validation_passed=validation_passed,pv_final_issues=issues,pv_repair_attempts=len(history),pv_repair_history=history,
        trace=trace,database_log=env.log,model_calls=client.calls,db_calls=db.calls,db_cache_hits=db.cache_hits,
        tokens=dict(client.tokens),usage_missing_calls=client.usage_missing_calls,model_log=client.log,seconds=time.monotonic()-started)
    if failure:result.update(failure_kind=failure,retryable=retryable)
    return result
