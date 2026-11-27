"""Offline checks of Maple rule decisions, metering, isolation and retrieval qualification."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import sqlite3

import pytest
from prove.database import Database
from prove.models import ModelBudgetExceeded
from topline.methods.maple import repair,preflight
from topline.methods.maple.support import get_or_create_db,clear_setup_cache
from topline.methods.maple.retrieval import QdrantRetrieval,RetrievalUnavailable

class TestRetrieval:
    """Explicit synthetic fixture only, never available in the production CLI."""
    __test__=False
    def __init__(self,answers=()):self.answers=list(answers)
    def validate(self,db_id):pass
    def validate_schema(self,db_id,schema):pass
    def query(self,*args):return self.answers

class Scripted:
    def __init__(self,script=(),max_calls=6):
        self.script=list(script);self.calls=0;self.max_calls=max_calls
        self.tokens={'prompt_tokens':0,'completion_tokens':0};self.log=[];self.usage_missing_calls=0
    def ask_text(self,messages):
        assert len(messages)==1 and messages[0]["role"]=="user"
        prompt=messages[0]["content"]
        if self.calls>=self.max_calls:raise ModelBudgetExceeded('budget')
        self.calls+=1;self.log.append(dict(prompt=prompt,status='ok'))
        return self.script.pop(0)

@pytest.fixture(autouse=True)
def fake_official_classifier(monkeypatch):
    # Explicit offline fixture: never a production NLP fallback.
    class Classifier:
        meta = {"version": "test-fixture"}
        def __call__(self, text):
            label = {"2001-06-15": "DATE", "1998-03-20": "DATE",
                     "June 15, 2001": "DATE", "at noon": "TIME",
                     "one hundred": "CARDINAL"}.get(text)
            return SimpleNamespace(ents=[SimpleNamespace(label_=label)] if label else [])
    monkeypatch.setattr("topline.methods.maple.support._load_classifier", lambda: Classifier())


@pytest.fixture(autouse=True)
def fake_text_transport(monkeypatch):
    monkeypatch.setattr("topline.methods.maple.adapter.ask_text", lambda client, messages: client.ask_text(messages))


@pytest.fixture
def example(tmp_path):
    path=tmp_path/'test.sqlite'
    with sqlite3.connect(path) as con:
        con.executescript("CREATE TABLE t(id INTEGER PRIMARY KEY,city TEXT,pop INTEGER,dt TEXT);INSERT INTO t VALUES(1,'Paris',100,'2001-06-15'),(2,'Rome',200,'1998-03-20')")
    return dict(qid=0,db_id='t',question='List IDs.',candidate_sql='SELECT id FROM t'),path

@pytest.mark.parametrize('sql,expected',[
    ('SELECT id FROM t','SELECT id FROM t'),
    ('SELECT cityy FROM t','SELECT t.city FROM t'),
])
def test_rules_without_model(example,sql,expected):
    item,path=example
    result=repair({**item,'candidate_sql':sql},Database(path,max_calls=30),Scripted(),retrieval=TestRetrieval())
    assert result['final_sql']==expected
    assert result['status']=='completed' and result['model_calls']==0
    assert result['db_calls']<=30


def test_linked_numeric_rule_uses_actual_execution(example):
    item,path=example
    result=repair({**item,'candidate_sql':'SELECT pop/3 FROM t WHERE id=1'},Database(path,max_calls=30),Scripted(),retrieval=TestRetrieval())
    assert result['status']=='completed'
    assert 'CAST' in result['final_sql'].upper()


def test_semantic_value_retrieval_is_not_silently_empty(example):
    item,path=example;retrieval=TestRetrieval([('Paris',0.99)])
    client=Scripted(["```sql\nSELECT id FROM t WHERE city = 'Paris'\n```"])
    result=repair({**item,'candidate_sql':"SELECT id FROM t WHERE city='Berlin'"},Database(path,max_calls=30),client,retrieval=retrieval)
    assert result['model_calls']==1 and result['retrieval_calls']>=1
    assert 'semantically similar value' in client.log[0]['prompt']
    assert 'Paris' in result['final_sql']


def test_no_provider_is_blocked_before_model(example):
    item,path=example;client=Scripted()
    with pytest.raises(RuntimeError,match='explicit retrieval'):repair(item,Database(path),client)
    assert client.calls==0


def test_gold_context_rejected(example):
    item,path=example
    with pytest.raises(ValueError,match='evaluation metadata'):
        repair({**item,'context':{'gold':'SELECT 1'}},Database(path),Scripted(),retrieval=TestRetrieval())


def test_shared_schema_never_shares_live_budget(example):
    item,path=example;clear_setup_cache()
    first=Database(path,max_calls=1);old=get_or_create_db('t',first)
    assert old.execute_query('SELECT 1')==[(1,)]
    second=Database(path,max_calls=1);new=get_or_create_db('t',second)
    assert old is not new and old._db is first and new._db is second
    assert new.execute_query('SELECT 2')==[(2,)]
    assert first.calls==second.calls==1
    assert first.maple_setup_calls>0 and getattr(second,'maple_setup_calls',0)==0


def test_concurrent_cases_bind_own_db_and_client(example):
    item,path=example;clear_setup_cache()
    def run(qid):
        client=Scripted([f'```sql\nSELECT id FROM t WHERE id={qid+1}\n```'])
        db=Database(path,max_calls=30)
        result=repair({**item,'qid':qid,'candidate_sql':"SELECT id FROM t WHERE city='Berlin'"},db,client,retrieval=TestRetrieval())
        return result,db
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,[0,1]))
    for qid,(result,db) in enumerate(results):
        assert f'= {qid+1}' in result['final_sql']
        assert result['model_calls']==1 and result['db_calls']==db.calls


def test_setup_preserves_database_and_has_separate_accounting(example):
    from prove.data import sha256
    item,path=example;clear_setup_cache();db=Database(path,max_calls=1)
    before=sha256(path);result=preflight('t',db,TestRetrieval())
    assert result['database_sha256']==before==sha256(path)
    assert result['setup_db_calls']==len(result['setup_log'])>0
    assert db.calls==0


def test_qdrant_provider_requires_correct_complete_documents():
    class Client:
        def collection_exists(self,name):return True
        def get_collection(self,name):return SimpleNamespace(points_count=1,config=SimpleNamespace(params=SimpleNamespace(vectors={'fast-bge-small-en':SimpleNamespace(size=384,distance='Cosine')})))
        def scroll(self,**kwargs):return [SimpleNamespace(payload={'document':'Paris'})],None
        def query(self,**kwargs):return [SimpleNamespace(metadata={'document':'Paris'},score=.99)]
    provider=QdrantRetrieval(Client(),'SPIDER')
    with pytest.raises(RetrievalUnavailable):provider.validate('t')
    provider.validate_schema('t',{'t':{'city':{'distinct_val':{'Paris'}}}})
    assert provider.query('t','T','CITY','Berlin')==[('Paris',.99)]
    with pytest.raises(RetrievalUnavailable,match='documents differ'):
        provider.validate_schema('t',{'t':{'city':{'distinct_val':{'Rome'}}}})


def test_missing_vector_collection_is_not_treated_as_zero_matches():
    provider=QdrantRetrieval(SimpleNamespace(collection_exists=lambda name:False),'SPIDER')
    with pytest.raises(RetrievalUnavailable,match='Missing Maple collection'):
        provider.validate_schema('t',{'t':{'city':{'distinct_val':{'Paris'}}}})


def test_budget_exhaustion_preserves_original(example):
    item,path=example
    result=repair({**item,'candidate_sql':"SELECT id FROM t WHERE city='Berlin'"},Database(path,max_calls=30),Scripted(max_calls=0),retrieval=TestRetrieval())
    assert result['status']=='model_budget_exhausted' and result['candidate_sql']==result['final_sql']


def test_upstream_sql_extractor_does_not_invent_fences():
    from topline.methods.maple.adapter import parse_sql_from_string
    assert parse_sql_from_string("SELECT 1").startswith("error:")
    assert parse_sql_from_string("```sql\nSELECT 1\n```")=="SELECT 1"


def test_official_entity_labels_not_regex_shapes():
    from topline.methods.maple.support import is_date, is_time, is_number
    assert is_date("June 15, 2001") and is_time("at noon") and is_number("one hundred")
    assert not is_date("Paris") and not is_time("Paris") and not is_number("Paris")


def test_missing_classifier_blocks_even_cached_setup(example, monkeypatch):
    import topline.methods.maple.support as support
    item,path=example
    support.get_or_create_db("t", Database(path))
    def unavailable():
        raise support.SetupUnavailable("official classifier missing")
    monkeypatch.setattr(support, "_load_classifier", unavailable)
    with pytest.raises(support.SetupUnavailable, match="classifier missing"):
        support.get_or_create_db("t", Database(path))
