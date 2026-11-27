"""Protocol and resource regressions; injected HTTP responses never use a model."""
import json
from pathlib import Path
import sqlite3
from urllib.error import URLError

import pytest
from prove.config import Settings
from prove.database import Database
from prove.models import Client
from prove.replay import replay_client
from topline.methods.self_refine import repair


def database(tmp_path, max_calls=30):
    path = tmp_path/'db.sqlite'
    with sqlite3.connect(path) as con:
        con.execute('CREATE TABLE t(id INTEGER)')
        con.execute('INSERT INTO t VALUES (1)')
    return Database(path, max_calls=max_calls)


def item(**extra):
    return dict(qid=0,db_id='db',question='Return every id.',candidate_sql='SELECT 0',context={},**extra)


def client(answers, max_calls=6):
    return replay_client(answers,Settings(max_llm_calls=max_calls))


def test_keep_stops_without_rewrite_and_counts_schema(tmp_path):
    model,transport=client([dict(verdict='KEEP',issues=[])])
    db=database(tmp_path)
    result=repair(item(),db,model)
    assert result['final_sql']=='SELECT 0'
    assert result['status']=='self_assessed_keep'
    assert result['model_calls']==len(transport.requests)==1
    assert result['db_calls']==2  # initial execution + schema read
    assert result['verified_units']==0
    packet=json.loads(transport.requests[0]['messages'][1]['content'].split('\nJSON schema:\n')[0])
    assert 'CREATE TABLE t' in packet['schema']
    assert packet['history']==[]


def test_refine_adopts_and_revisits_feedback_with_history(tmp_path):
    model,transport=client([dict(verdict='REVISE',issues=['Return ids from t']),
        dict(sql='SELECT id FROM t'),dict(verdict='KEEP',issues=[])])
    result=repair(item(),database(tmp_path),model)
    assert result['final_sql']=='SELECT id FROM t'
    assert result['repair_decision']=='adopted'
    assert result['accepted_units']==1 and result['verified_units']==0
    assert result['model_calls']==3 and result['db_calls']==3
    packet=json.loads(transport.requests[2]['messages'][1]['content'].split('\nJSON schema:\n')[0])
    assert packet['history'][0]['proposed_sql']=='SELECT id FROM t'
    assert packet['execution']['sample']==[[1]]


def test_invalid_revision_keeps_previous_query(tmp_path):
    model,_=client([dict(verdict='REVISE',issues=['Use ids']),dict(sql='SELECT missing FROM t'),
                    dict(verdict='KEEP',issues=[])])
    result=repair(item(),database(tmp_path),model)
    assert result['final_sql']=='SELECT 0'
    assert result['final_execution']['sample']==[[0]]
    refinement=next(e for e in result['trace'] if e['stage']=='refinement')
    assert not refinement['adopted'] and refinement['execution']['status']=='error'


def test_write_revision_is_rejected_without_mutation(tmp_path):
    db=database(tmp_path)
    model,_=client([dict(verdict='REVISE',issues=['Use ids']),dict(sql='DELETE FROM t')])
    result=repair(item(),db,model,max_rounds=1)
    assert result['final_sql']=='SELECT 0'
    assert not next(e for e in result['trace'] if e['stage']=='refinement')['adopted']
    with sqlite3.connect(db.path) as con:assert con.execute('SELECT id FROM t').fetchall()==[(1,)]


def test_one_call_budget_allows_feedback_but_no_refinement(tmp_path):
    model,_=client([dict(verdict='REVISE',issues=['Use ids'])],max_calls=1)
    result=repair(item(),database(tmp_path),model)
    assert result['model_calls']==1 and result['status']=='budget_exhausted'
    assert result['final_sql']=='SELECT 0'


def test_db_budget_before_schema_does_not_spend_model_calls(tmp_path):
    model,_=client([])
    result=repair(item(),database(tmp_path,max_calls=1),model)
    assert result['db_calls']==1 and result['model_calls']==0
    assert result['status']=='budget_exhausted'


def test_transport_failure_after_adoption_retains_checkpoint_and_accounting(tmp_path):
    answers=iter([dict(verdict='REVISE',issues=['Use ids']),dict(sql='SELECT id FROM t')])
    requests=[]
    def transport(request,timeout):
        import io
        requests.append(json.loads(request.data))
        if len(requests)>2:raise URLError('redacted offline failure')
        return io.BytesIO(json.dumps(dict(choices=[dict(finish_reason='stop',
            message=dict(content=json.dumps(next(answers))))],
            usage=dict(prompt_tokens=10,completion_tokens=3))).encode())
    model=Client('https://offline.invalid/v1','offline','',transport=transport,max_calls=6)
    result=repair(item(),database(tmp_path),model)
    assert result['final_sql']=='SELECT id FROM t'
    assert result['model_calls']==len(requests)==4
    assert result['status']=='model_error'
    assert result['failure_kind']=='transport_error' and result['retryable']
    assert result['final_execution']['sample']==[[1]]
    assert result['usage_missing_calls']==2
    assert result['tokens']==dict(prompt_tokens=20,completion_tokens=6)
    assert 'redacted offline failure' not in json.dumps(result)


def test_contract_retry_consumes_shared_call_budget(tmp_path):
    model,_=client([dict(verdict='KEEP',issues='wrong type'),dict(verdict='KEEP',issues=[])])
    result=repair(item(),database(tmp_path),model)
    assert result['model_calls']==2 and result['status']=='self_assessed_keep'
    assert result['model_log'][0]['error']=='schema_validation_error'


@pytest.mark.parametrize('bad', [{'gold_sql':'SELECT 1'}, {'context':{'gold':'SELECT 1'}}])
def test_gold_and_evaluation_metadata_rejected_before_queries(tmp_path,bad):
    data=item();data.update(bad)
    db=database(tmp_path);model,_=client([])
    with pytest.raises(ValueError):repair(data,db,model)
    assert db.calls==0 and model.calls==0
