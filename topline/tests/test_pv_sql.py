"""PV-SQL upstream differential checks and per-case resource boundaries."""
import io
import json
import sqlite3
from pathlib import Path

import pytest

from prove.database import Database
from prove.models import Client
from topline.methods.pv_sql import repair
from topline.methods.pv_sql.environment import BudgetEnvironment, DatabaseUnavailable
from topline.methods.pv_sql.upstream.pvsql import pv_sql as upstream
from topline.methods.pv_sql.upstream.pvsql.db import SQLiteEnv


class Transcript:
    def __init__(self, replies):
        self.replies=iter(replies);self.messages=[]
    def __call__(self, request, timeout=None):
        payload=json.loads(request.data);self.messages.append(payload['messages'])
        assert 'response_format' not in payload
        text=next(self.replies)
        return io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content=text),finish_reason='stop')],usage=dict(prompt_tokens=3,completion_tokens=2))).encode())


@pytest.fixture
def database(tmp_path):
    path=tmp_path/'fixture.sqlite'
    with sqlite3.connect(path) as con:
        con.executescript('CREATE TABLE category(id INTEGER PRIMARY KEY); CREATE TABLE t(id INTEGER PRIMARY KEY, name TEXT, category_id INTEGER REFERENCES category(id)); INSERT INTO t VALUES (1,"Alice",NULL),(2,"Alice",NULL),(3,"Bob",NULL);')
    return path


def client(answers,cap=6):
    transport=Transcript(answers)
    return Client('http://offline.invalid/v1','fixture','',max_calls=cap,transport=transport),transport


def item(question='Show different names',sql='SELECT name FROM t'):
    return dict(qid=0,db_id='fixture',question=question,candidate_sql=sql,context={})


@pytest.mark.parametrize('question,candidate,repairs,rounds',[
    ('Show names','SELECT name FROM t',[],3),
    ('Show different names','SELECT name FROM t',['SELECT DISTINCT name FROM t'],3),
    ('Show different names','SELECT name FROM t',['SELECT name FROM t'],3),
    ('Show different names','SELECT name FROM t',['SELECT missing FROM t'],1),
    ('Show names','SELECT missing FROM t',['SELECT name FROM t'],3),
    ('What percentage of pupils that pass?','SELECT 1',['SELECT pupils / pass FROM t'],1),
])
def test_source_run_parity_after_omitting_generation(database,question,candidate,repairs,rounds):
    done=json.dumps(dict(action='done',relevant_columns={},value_mappings={}))
    expected_messages=[]
    upstream_answers=iter([done,candidate]+repairs)
    def source_llm(messages,temperature=0):
        expected_messages.append(messages)
        return next(upstream_answers)
    expected=upstream.PVSQL(SQLiteEnv(database),llm=source_llm,max_probes=5,max_repairs=rounds).run_with_trace(question)
    model,transport=client([done]+repairs)
    result=repair(item(question,candidate),Database(database,max_calls=30),model,max_rounds=rounds)
    assert result['final_sql']==expected.sql
    assert result['pv_repair_history']==expected.repair_history
    assert result['pv_final_issues']==expected.final_issues
    assert result['pv_repair_attempts']==expected.repair_attempts
    assert transport.messages==expected_messages[:1]+expected_messages[2:]
    assert result['verified_units']==0


def test_source_probe_and_repair_prompts_parity(database):
    question='Show different names';candidate='SELECT name FROM t'
    probe=json.dumps(dict(action='probe',probe_sql='SELECT DISTINCT name FROM t LIMIT 5',relevant_columns={'t':['name']},value_mappings={}))
    done=json.dumps(dict(action='done',relevant_columns={},value_mappings={}))
    revised='SELECT DISTINCT name FROM t'
    messages=[];answers=iter([probe,done,candidate,revised])
    def source_llm(msg,temperature=0):messages.append(msg);return next(answers)
    expected=upstream.PVSQL(SQLiteEnv(database),llm=source_llm,max_repairs=3).run_with_trace(question)
    model,transport=client([probe,done,revised])
    result=repair(item(question,candidate),Database(database,max_calls=30),model)
    assert transport.messages==messages[:2]+messages[3:]
    assert result['final_sql']==expected.sql
    assert result['trace'][0]['probes']==expected.probes


def test_grounding_call_cap_retains_frozen_candidate(database):
    probe=json.dumps(dict(action='probe',probe_sql='SELECT name FROM t LIMIT 5'))
    model,_=client([probe]*5,cap=5)
    result=repair(item(),Database(database,max_calls=30),model)
    assert result['status']=='budget_exhausted'
    assert result['final_sql']==item()['candidate_sql']
    assert result['model_calls']==5
    assert result['pv_repair_attempts']==0


def test_budgeted_schema_explain_cache_and_no_writes(database):
    db=Database(database,max_calls=4);env=BudgetEnvironment(db)
    native=SQLiteEnv(database)
    assert env.schema_overview()==native.schema_overview()
    assert env.get_foreign_keys()==native.get_foreign_keys()
    assert db.calls==1
    assert env.explain_err('SELECT name FROM t') is None
    assert env.explain_err('SELECT name FROM t') is None
    assert db.calls==2
    assert env.explain_err('DELETE FROM t')=='Only a single read query is allowed'
    assert db.calls==3
    assert env.execute('SELECT COUNT(*) FROM t')[1]==[(3,)]
    assert db.calls==4
    with pytest.raises(DatabaseUnavailable,match='budget_exhausted'):
        env.explain_err('SELECT 2')
    with sqlite3.connect(database) as con:assert con.execute('SELECT COUNT(*) FROM t').fetchone()==(3,)


def test_metadata_identifier_escaping_and_many_tables(tmp_path):
    path=tmp_path/'odd.sqlite'
    with sqlite3.connect(path) as con:
        con.execute('CREATE TABLE "a\""b"("c\""d" TEXT)')
        for i in range(40):con.execute(f'CREATE TABLE t{i}(id INT)')
    db=Database(path,max_calls=2);env=BudgetEnvironment(db)
    assert 'a"b' in env.schema_overview()
    assert db.calls==1
    assert env.schema_overview()==SQLiteEnv(path).schema_overview()


def test_gold_context_and_native_are_rejected(database):
    model,_=client([])
    bad=item();bad['context']={'gold_sql':'SELECT 1'}
    with pytest.raises(ValueError,match='context'):repair(bad,Database(database),model)
    db=Database(database);db.dialect='mysql'
    with pytest.raises(ValueError,match='SQLite'):repair(item(),db,model)


def test_upstream_snapshot_sha256():
    import hashlib
    folder=Path(__file__).parents[1]/'methods/pv_sql'
    provenance=json.loads((folder/'source.json').read_text())
    for name,digest in provenance['upstream_files'].items():
        assert hashlib.sha256((folder/'upstream'/name).read_bytes()).hexdigest()==digest


def test_shared_schema_precharge_is_not_double_counted(database):
    db=Database(database,max_calls=2)
    db.schema()
    db.topline_metadata_precharged=True
    assert db.calls==1
    env=BudgetEnvironment(db)
    assert env.schema_overview()==SQLiteEnv(database).schema_overview()
    assert env.get_foreign_keys()==SQLiteEnv(database).get_foreign_keys()
    assert db.calls==1
    assert env.log[0]['accounting']=='shared_precharged_schema_request'
    assert env.explain_err('SELECT name FROM t') is None
    assert db.calls==2
    with pytest.raises(DatabaseUnavailable,match='budget_exhausted'):
        env.execute('SELECT 1')


def test_precharged_snapshot_is_available_at_exhausted_request_budget(database):
    db=Database(database,max_calls=1)
    db.schema();db.topline_metadata_precharged=True
    env=BudgetEnvironment(db)
    assert 'Table t' in env.schema_overview()
    assert db.calls==1
    with pytest.raises(DatabaseUnavailable,match='budget_exhausted'):
        env.explain_err('SELECT name FROM t')
