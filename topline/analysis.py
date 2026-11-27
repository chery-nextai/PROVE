"""Paired audit of common fixed candidates, without selecting favorable repeats."""
from collections import Counter


def compare_rows(left, right):
    a,b = {r['qid']:r for r in left},{r['qid']:r for r in right}
    if len(a)!=len(left) or len(b)!=len(right) or a.keys()!=b.keys():
        raise ValueError('Expected identical unique qids')
    for qid in a:
        if any(a[qid].get(k)!=b[qid].get(k) for k in ('db_id','question','candidate_sql','context')):
            raise ValueError('Frozen candidate/task mismatch')
    return dict(total=len(a),different_final_sql=sum(a[q]['final_sql']!=b[q]['final_sql'] for q in a))


def run_health(rows):
    resource={'row_limit','timeout','evidence_byte_limit','budget_exhausted','model_budget_exhausted'}
    service={'model_error','infrastructure_error','baseline_unavailable','no_executable_output'}
    failures=[dict(qid=r['qid'],status=r['status'],kind=r.get('failure_kind')) for r in rows
              if r.get('failure_kind') or r['status'] in resource|service]
    return dict(completed=len(rows),technical_smoke_pass=not failures,resource_limited=sum(r['status'] in resource for r in rows),statuses=dict(Counter(r['status'] for r in rows)),
        changed=sum(r['candidate_sql']!=r['final_sql'] for r in rows),
        model_calls=sum(r.get('model_calls',0) for r in rows),
        db_calls=sum(r.get('db_calls',0) for r in rows),
        failures=failures)
