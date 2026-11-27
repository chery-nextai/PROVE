import json
from pathlib import Path
import pytest


def test_database_identity_and_source_drift(tmp_path):
    from topline.runtime import source_hash
    folder=tmp_path/'method';folder.mkdir();(folder/'a.py').write_text('x=1')
    before=source_hash(folder)
    (folder/'a.py').write_text('x=2')
    assert source_hash(folder)!=before


def test_sample_covers_databases_without_gold(tmp_path):
    from topline.protocol import sample_items
    items=[dict(qid=i,db_id=db,question='Q',candidate_sql='SELECT 1',context={}) for i,db in enumerate(['a','a','b','b'])]
    selected=sample_items(items,per_database=1)
    assert [r['qid'] for r in selected]==[0,2]
    assert all('gold_sql' not in r for r in selected)


def test_aggregate_detects_incomparable_candidates():
    from topline.analysis import compare_rows
    a=[dict(qid=0,db_id='a',candidate_sql='SELECT 1',final_sql='SELECT 2')]
    b=[dict(qid=0,db_id='a',candidate_sql='SELECT 3',final_sql='SELECT 2')]
    with pytest.raises(ValueError,match='candidate'):compare_rows(a,b)


def test_text_transport_preserves_messages_and_counts_retry():
    import io
    from urllib.error import URLError
    from prove.models import Client
    from topline.common import ask_text
    requests=[]
    def transport(request,timeout):
        requests.append(json.loads(request.data))
        if len(requests)==1:raise URLError('private endpoint detail')
        return io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content='SELECT 1'),finish_reason='stop')],usage=dict(prompt_tokens=2,completion_tokens=3))).encode())
    client=Client('http://example.invalid/v1','mock','secret',transport=transport,max_calls=2)
    messages=[dict(role='user',content='Original prompt')]
    assert ask_text(client,messages)=='SELECT 1'
    assert client.calls==2 and client.usage_missing_calls==1
    assert client.tokens==dict(prompt_tokens=2,completion_tokens=3)
    assert requests[0]['messages']==messages
    assert 'response_format' not in requests[0]
    assert 'private endpoint detail' not in json.dumps(client.log)
    assert 'secret' not in json.dumps(client.log)


def test_text_transport_honors_no_retry_auth_failure():
    from urllib.error import HTTPError
    from prove.models import Client,ModelRequestFailed
    from topline.common import ask_text
    def transport(request,timeout):raise HTTPError(request.full_url,401,'sensitive',{},None)
    client=Client('http://example.invalid/v1','mock','secret',transport=transport,max_calls=6)
    with pytest.raises(ModelRequestFailed):ask_text(client,[dict(role='user',content='Q')])
    assert client.calls==1 and client.usage_missing_calls==1


def test_runtime_unchanged_independent_run(tmp_path):
    import sqlite3
    from topline.runtime import run
    from prove.data import sha256
    root=tmp_path/'repo';(root/'configs/benchmarks').mkdir(parents=True)
    (root/'tasks.jsonl').write_text(json.dumps(dict(qid=0,db_id='db',question='Q',context={})))
    (root/'candidates.jsonl').write_text(json.dumps(dict(qid=0,candidate_sql='SELECT 1')))
    dbroot=root/'data/database/db';dbroot.mkdir(parents=True)
    with sqlite3.connect(dbroot/'db.sqlite') as con:con.execute('CREATE TABLE t(id)')
    (root/'database-manifest.json').write_text(json.dumps(dict(count=1,tasks_sha256=sha256(root/'tasks.jsonl'),normalized_candidates_sha256=sha256(root/'candidates.jsonl'),databases={'db':dict(file='db/db.sqlite',bytes=(dbroot/'db.sqlite').stat().st_size,sha256=sha256(dbroot/'db.sqlite'))})))
    (root/'configs/benchmarks/spider.json').write_text(json.dumps(dict(dataset='spider',family='spider',tasks='tasks.jsonl',candidates='candidates.jsonl',db_root='data/database',manifest='database-manifest.json')))
    selected=root/'selected.jsonl';selected.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',context={},candidate_sql='SELECT 1')))
    output=tmp_path/'output'
    assert run(root,'spider','unchanged',selected,output)['model_calls']==0
    assert json.loads((output/'manifest.json').read_text())['identity']['topline_sha256']
    assert run(root,'spider','unchanged',selected,output,resume=True)['completed']==1
    selected.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',context={},candidate_sql='SELECT 2')))
    with pytest.raises(ValueError,match='frozen'):run(root,'spider','unchanged',selected,tmp_path/'other')


def test_health_marks_resource_failures():
    from topline.analysis import run_health
    for status in ['row_limit','timeout','evidence_byte_limit','model_error','budget_exhausted']:
        result=run_health([dict(qid=0,candidate_sql='SELECT 1',final_sql='SELECT 1',status=status)])
        assert result['technical_smoke_pass'] is False
        assert len(result['failures'])==1


def test_missing_maple_resources_fail_before_online_run(tmp_path):
    from topline.resources import maple_provider
    from topline.runtime import method_repair
    with pytest.raises(ValueError,match='prepared'):method_repair('maple')
    with pytest.raises(ValueError,match='unavailable'):
        maple_provider(tmp_path,'spider',dict(path='missing',model_cache='missing'))


def test_text_transport_retries_truncated_http_body():
    import io
    from http.client import IncompleteRead
    from prove.models import Client
    from topline.common import ask_text
    count=0
    def transport(request,timeout):
        nonlocal count
        count+=1
        if count==1:raise IncompleteRead(b'{',10)
        return io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content='SELECT 1'),finish_reason='stop')],usage=dict(prompt_tokens=2,completion_tokens=3))).encode())
    client=Client('http://example.invalid/v1','mock','secret',transport=transport,max_calls=2)
    assert ask_text(client,[dict(role='user',content='Q')])=='SELECT 1'
    assert client.calls==2 and client.log[0]['error']=='transport_error'
