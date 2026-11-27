"""Real SQLite plus HTTP serialization, using offline response playback only."""
import json
import sqlite3
import pytest
from prove.database import Database, NativeDatabase
from prove.models import Client
from prove.pipeline import repair

from tests.helpers import Remote

ITEM = dict(qid='test', db_id='test', question='Return IDs', candidate_sql='SELECT id, city FROM t')
REQ = {'requirements': [dict(quote='IDs', meaning='IDs only', aspect='output', ambiguous=False)]}
PROPOSAL = {'action': {'kind': 'propose', 'probes': [], 'unit': dict(sql='SELECT id FROM t',
    requirement_quote='IDs', original_defect='Extra city', dependency='One output change', preserve=['All IDs'])}}

def review(packet, judgment='supported', probes=None):
    return dict(sql_id=packet['sql_id'], original_defect=judgment, coverage=judgment,
        preservation=judgment, checks=[dict(aspect=k, verdict=judgment, basis='task',
        references=[], reason='IDs only') for k in packet['changes']],
        complete=judgment == 'supported', reason='Output requirement', probes=probes or [])

def setup(tmp_path, answers, max_calls=6, db_calls=100):
    path = tmp_path / 'test.sqlite'
    with sqlite3.connect(path) as con:
        con.execute('CREATE TABLE t(id INTEGER PRIMARY KEY, city TEXT)')
        con.executemany('INSERT INTO t VALUES (?, ?)', [(1, 'A'), (2, 'B')])
    remote = Remote(answers)
    client = Client('https://example.invalid/v1', 'offline', 'test', max_calls=max_calls,
                    transport=remote, enable_thinking=False)
    return Database(path, max_calls=db_calls), client, remote

@pytest.mark.parametrize('retry', [False, True])
def test_accept_and_serialization(tmp_path, retry):
    db, client, remote = setup(tmp_path, ([{}] if retry else []) + [REQ, PROPOSAL, review])
    result = repair(ITEM, db, client)
    assert result['final_sql'] == 'SELECT id FROM t' and result['status'] == 'verified'
    assert result['verified_units'] == 1
    assert result['model_calls'] == len(remote.requests) == 3 + int(retry)
    assert client.tokens == dict(prompt_tokens=7 * client.calls, completion_tokens=3 * client.calls)
    assert [p['response_format']['json_schema']['name'] for p in remote.requests][-3:] == [
        'Requirements', 'UnitActionEnvelope', 'UnitReview']
    assert db.execute(result['final_sql'])['rows'] == [(1,), (2,)]
    if retry:
        assert [m['role'] for m in remote.requests[1]['messages']] == ['system', 'user', 'assistant', 'user']

def test_rejection(tmp_path):
    db, client, _ = setup(tmp_path, [REQ, PROPOSAL, lambda p: review(p, 'refuted'), {'action': {'kind': 'finish'}}])
    result = repair(ITEM, db, client)
    assert result['final_sql'] == ITEM['candidate_sql'] and result['verified_units'] == 0
    assert any(t.get('reason') == 'refuted' for t in result['trace'])

def test_evidence_rereview(tmp_path):
    probe = dict(sql='SELECT count(*) FROM t', role='data_context', predicate='positive_count', meaning='Rows exist')
    def supported(packet):
        assert packet['observations'][0]['id'] == 'obs0'
        assert packet['observations'][0]['predicate_observed'] is True
        return review(packet)
    db, client, _ = setup(tmp_path, [REQ, PROPOSAL, lambda p: review(p, 'unresolved', [probe]), supported])
    result = repair(ITEM, db, client)
    assert result['status'] == 'verified' and result['model_calls'] == 4
    assert any(t['stage'] == 'unit_review_update' for t in result['trace'])

def test_budgets_and_failed_contract(tmp_path):
    db, client, _ = setup(tmp_path, [REQ], max_calls=1)
    result = repair(ITEM, db, client)
    assert result['status'] == 'budget_exhausted' and result['final_sql'] == ITEM['candidate_sql']
    failed = Client('https://example.invalid', 'offline', 'test', transport=Remote([{}, {}]))
    result = repair(ITEM, db, failed)
    assert result['execution_status'] == 'protocol_error'
    assert result['failure_kind'] == 'schema_validation_error' and result['model_calls'] == 2

def test_cache_and_shape(tmp_path):
    from prove.contracts import Probe
    from prove.evidence import observe
    db, _, _ = setup(tmp_path, [], db_calls=1)
    db.execute('SELECT id FROM t')['rows'].clear()
    assert db.execute('SELECT id FROM t')['rows'] == [(1,), (2,)]
    assert db.calls == 1 and db.cache_hits == 1
    assert db.execute('SELECT city FROM t')['status'] == 'budget_exhausted'
    probe = Probe(sql='SELECT id FROM t', role='original_defect', predicate='positive_count', meaning='Invalid scalar')
    assert observe(db, probe)['execution']['status'] == 'unavailable'

def test_native_types():
    from decimal import Decimal
    calls = []
    def executor(*args):
        calls.append(args)
        return dict(status='ok', rows=[(Decimal('0.1234567890123456789'),)], columns=['x'], row_count=1)
    db = NativeDatabase('postgresql', 'private-target', (), executor=executor, max_calls=1)
    result = db.execute('SELECT 1')
    assert result['rows'][0][0] == Decimal('0.1234567890123456789')
    assert result['sample'] == [['0.1234567890123456789']]
    assert db.execute('SELECT 1') == result and len(calls) == 1
    assert 'private-target' not in repr(db)


def test_malformed_original_sql_is_structured_failure(tmp_path):
    db, client, _ = setup(tmp_path, [REQ, PROPOSAL])
    item = dict(ITEM, candidate_sql='SELECT id FROM t WHERE')
    result = repair(item, db, client)
    assert result['final_sql'] == item['candidate_sql']
    assert result['status'] == result['failure_kind'] == 'sql_parse_error'
    assert result['execution_status'] == 'protocol_error'
    assert result['trace'][-1]['error_type'] == 'ParseError'


def test_later_parse_failure_preserves_accepted_checkpoint(tmp_path, monkeypatch):
    import prove.pipeline as pipeline
    from sqlglot.errors import ParseError
    original_query = pipeline.query
    def query(sql, dialect):
        if 'WHERE id > 0' in sql:
            raise ParseError('Offline parser failure after checkpoint')
        return original_query(sql, dialect)
    monkeypatch.setattr(pipeline, 'query', query)
    def partial(packet):
        value = review(packet)
        value['complete'] = False
        return value
    proposal = json.loads(json.dumps(PROPOSAL))
    proposal['action']['unit']['sql'] = 'SELECT id FROM t WHERE id > 0'
    db, client, _ = setup(tmp_path, [REQ, PROPOSAL, partial, proposal])
    result = repair(ITEM, db, client)
    assert result['final_sql'] == 'SELECT id FROM t'
    assert result['accepted_units'] == 1
    assert result['failure_kind'] == 'sql_parse_error'


def test_unresolvable_implicit_foreign_key_is_rejected(tmp_path):
    from prove.schema import Schema, SchemaMetadataUnavailable
    db, client, _ = setup(tmp_path, [])
    with sqlite3.connect(db.path) as con:
        con.executescript('CREATE TABLE parent(id); CREATE TABLE child(id REFERENCES parent);')
    with pytest.raises(SchemaMetadataUnavailable):
        Schema(db, 'test')
    result = repair(ITEM, db, client)
    assert result['final_sql'] == ITEM['candidate_sql']
    assert result['failure_kind'] == 'schema_metadata_unavailable'
    assert result['execution_status'] == 'database_error'
    assert client.calls == 0


def test_valid_implicit_foreign_key_remains_exact(tmp_path):
    from prove.schema import Schema
    db, _, _ = setup(tmp_path, [])
    with sqlite3.connect(db.path) as con:
        con.executescript('CREATE TABLE parent(a,b,PRIMARY KEY(a,b)); '
                          'CREATE TABLE child(x,y,FOREIGN KEY(x,y) REFERENCES parent);')
    schema = Schema(db, 'test')
    assert schema.table('child').foreign_key_groups == ((('x', 'y'), 'parent', ('a', 'b')),)


def test_optional_blob_budget_rejects_complete_observation(tmp_path):
    from prove.contracts import Probe
    from prove.evidence import observe
    db, _, _ = setup(tmp_path, [])
    sql = 'SELECT zeroblob(10000)'
    assert db.execute(sql)['status'] == 'ok'  # Default retains paper behavior.
    bounded = Database(db.path, max_evidence_bytes=64)
    result = bounded.execute(sql)
    assert result['status'] == 'evidence_byte_limit'
    assert result['evidence_complete'] is False and result['sample'] == []
    assert 'rows' not in result and not bounded.has_result(sql)
    assert bounded.execute(sql) == result and bounded.cache_hits == 1
    observation = observe(bounded, Probe(sql=sql, role='data_context', predicate='sample', meaning='Blob'))
    assert observation['predicate_observed'] is None
    assert observation['execution']['status'] == 'evidence_byte_limit'
    assert bounded.execute('SELECT 1')['status'] == 'ok'


def test_native_evidence_budget_and_invalid_configuration():
    def executor(*args):
        return dict(status='ok', rows=[(b'x' * 1000,)], columns=['data'], row_count=1)
    db = NativeDatabase('postgresql', 'private', (), executor=executor, max_evidence_bytes=32)
    assert db.execute('SELECT 1')['status'] == 'evidence_byte_limit'
    for invalid in [0, -1, True, 1.5]:
        with pytest.raises(ValueError, match='max_evidence_bytes'):
            NativeDatabase('postgresql', 'private', (), max_evidence_bytes=invalid)
