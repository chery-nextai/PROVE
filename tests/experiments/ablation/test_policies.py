"""Paper policy replay tests; source-derived fingerprints require no COVER checkout.

Golden requests and complete result records were generated against the original
paper policy implementation with time.monotonic frozen. Version labels are the
only omitted result field; timing remains zero in prompts and HTTP request logs.
"""
import hashlib
import json
import sqlite3
from unittest.mock import patch

import pytest

from prove.database import Database
from prove.experiments import policies
from prove.models import Client


ARMS = ('full', 'without_task_grounding', 'without_low_cost_findings',
        'without_adaptive_probes', 'execution_only_acceptance',
        'without_incremental_update', 'iterative_repair')
ITEM = dict(qid='paper-replay', db_id='test', question='Return IDs',
            candidate_sql='SELECT id, city FROM t')
REQUIREMENTS = {'requirements': [dict(quote='IDs', meaning='IDs only', aspect='output', ambiguous=False)]}


def proposal(sql='SELECT id FROM t'):
    return {'action': {'kind': 'propose', 'probes': [], 'unit': dict(sql=sql,
        requirement_quote='IDs', original_defect='Extra city', dependency='One output correction', preserve=['All IDs'])}}


def review(packet, complete=True, judgment='supported', probes=None):
    return dict(sql_id=packet['sql_id'], original_defect=judgment, coverage=judgment,
        preservation=judgment, checks=[dict(aspect=k, verdict=judgment, basis='task',
        references=[], reason='IDs requested') for k in packet['changes']],
        complete=complete, reason='Output requirement', probes=probes or [])


from tests.helpers import Remote


def answers_for(arm):
    if arm == 'iterative_repair':
        return [dict(sql='SELECT id FROM t')]
    if arm == 'without_task_grounding':
        return [proposal(), review]
    if arm == 'execution_only_acceptance':
        return [REQUIREMENTS, proposal(), {'action': {'kind': 'finish'}}]
    if arm == 'without_incremental_update':
        return [REQUIREMENTS, proposal(), lambda p: review(p, complete=False),
                proposal('SELECT id FROM t ORDER BY id'), review]
    return [REQUIREMENTS, proposal(), review]


def run_replay(tmp_path, arm, *, retry=False, repair=None, database=None, client_type=None,
               answers=None, max_calls=6):
    path = tmp_path / 'replay.sqlite'
    if not path.exists():
        with sqlite3.connect(path) as con:
            con.execute('CREATE TABLE t(id INTEGER PRIMARY KEY, city TEXT)')
            con.executemany('INSERT INTO t VALUES (?, ?)', [(1, 'A'), (2, 'B')])
    remote = Remote(([{}] if retry else []) + (answers_for(arm) if answers is None else answers))
    client = (client_type or Client)('https://example.invalid/v1', 'offline-27b', 'local-test',
        max_calls=max_calls, transport=remote, enable_thinking=False, reasoning_effort='low', max_tokens=2048)
    client.offline_replay = True  # Original launcher guard; no PROVE policy guard is required.
    db = (database or Database)(path)
    with patch('time.monotonic', return_value=123.0):
        result = (repair or policies.repair)(ITEM, db, client, arm=arm)
    return result, remote.requests


def normalized_result(result):
    return {key: value for key, value in result.items() if key not in {'method_version', 'seconds'}}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':')).encode()).hexdigest()


# Generated from the read-only historical source and checked against PROVE.
GOLDEN = {'full/normal': {'requests_sha256': 'c76a4b965cab9b4c3117a6b45caca09e1f35484346d44f94e541c8ef2be6bb28',
                 'result_sha256': 'f293cb1c6f52b575c351971bda0c7783910b53f20964e883c6203b324e7dac31'},
 'full/retry': {'requests_sha256': '1be0bc408270a8e0fe4c66672f3fc2abfc5f17f12a0ce8a86c63f6688f4a9823',
                'result_sha256': '1bd9a6145fe51588a4158a26520ba5921a6aac3a82f6c7b768cab2ed5b55b58c'},
 'without_task_grounding/normal': {'requests_sha256': 'bcd7d7ac838c096770cbdc1cf5a03353609f9dd6a1beba70807e3b61b103fcfc',
                                   'result_sha256': 'c017318d5202b4dbd76c87df8ae5828cd8caf43ab3c8c8f7a4a63281bbcc02e7'},
 'without_task_grounding/retry': {'requests_sha256': 'd0b382ed1b2c96bcfa372d8606701001047a49d4a40fa0079a7b2736fdd9c4d3',
                                  'result_sha256': '3a979d092561892aa707f48187307b06c0c2c72fa951d8566c0a75a570dc316c'},
 'without_low_cost_findings/normal': {'requests_sha256': '4dc108df4a424ca05d1ed50897aa7c021f4e978c89d056d7910421844f6a271c',
                                      'result_sha256': '7bf54b115480755c76a93c7723d53d095bf4a6bf04ef9e84c5264a8888761812'},
 'without_low_cost_findings/retry': {'requests_sha256': 'f3b1936aa694a6eb48add6fba52c9a5b2ce45488f016ab34c8850c04ad7e4aca',
                                     'result_sha256': 'f8de707ffbdd7866b70b0db2772f515605e3905587d81cf9cad84329f1f51586'},
 'without_adaptive_probes/normal': {'requests_sha256': '68e2781e83f89bc8e6c06026d819c44618c15f24439962da81461ba4867f7a2d',
                                    'result_sha256': 'bd88bc88dda449d23b217f8b526e1a8e79150fbe1a3fb0743514cc172f4621e1'},
 'without_adaptive_probes/retry': {'requests_sha256': 'e8b8d87ec1bc41415b47c57ee26aef60882159f3da0c9e26c4efe16d8bbb6f21',
                                   'result_sha256': 'e4947e2ed322e7454e841fe5bea3199aa839262a0f1bf10daa3645806234cc5e'},
 'execution_only_acceptance/normal': {'requests_sha256': 'bc22578b2239099a8631a45ea14aa7035cf8d58027c9dafdf27cd1827da639d9',
                                      'result_sha256': 'fc3358650f0c78d1be0a719cbb0c10c38edd54b78b9aac0e5f8e207edcbc8597'},
 'execution_only_acceptance/retry': {'requests_sha256': '893f42de88074148c26347332a011057a323b01b7175448e1251dd0ba9958e20',
                                     'result_sha256': 'e8c465db904885e625c5be52eb9a89962f900f041432e3641c3d88fbd919b230'},
 'without_incremental_update/normal': {'requests_sha256': 'c72a4e924b9a67d306b930914452d1ec7b911e18b06f6cb6919a3eee63ca193f',
                                       'result_sha256': '1dcfabb79aa6634316fb90825ac831b177cbb153db8b136346b257228a9b59b1'},
 'without_incremental_update/retry': {'requests_sha256': 'abb7998696de9f9430f5f5926ce38340211d2df77cbc9032ef50797b807d14ad',
                                      'result_sha256': '5b9fa91043c7a8b482dd3594066920937e668c2f900d1141ac16e7c1c855caff'},
 'iterative_repair/normal': {'requests_sha256': '729c5cbe704427832ab39df942abf08c79fd7463e01984e7b80977cfba354cc3',
                             'result_sha256': '6d2a8268520c79177f8d4a3efdd19fbe90700cb17cb88f9b83faf90ace2a8076'},
 'iterative_repair/retry': {'requests_sha256': '9533ffdf34f6d831ea9caf39f7b17c2df1a6da10c97d85ef5bf97a89bded3357',
                            'result_sha256': 'c87e4a99b21a34ac1191304ac4743261cb0f1733295d96eff791b43425f284d1'}}


@pytest.mark.parametrize('arm', ARMS)
@pytest.mark.parametrize('retry', [False, True])
def test_source_requests_and_result_records(tmp_path, arm, retry):
    result, requests = run_replay(tmp_path, arm, retry=retry)
    expected = GOLDEN[arm + ('/retry' if retry else '/normal')]
    assert fingerprint(requests) == expected['requests_sha256']
    assert fingerprint(normalized_result(result)) == expected['result_sha256']
    assert result['model_calls'] == len(requests) <= 6
    assert result['tokens'] == dict(prompt_tokens=7 * len(requests), completion_tokens=3 * len(requests))
    assert all(p['response_format']['type'] == 'json_schema' for p in requests)
    assert result['final_sql'] == ('SELECT id FROM t ORDER BY id' if arm == 'without_incremental_update'
                                   else 'SELECT id FROM t')


def test_task_grounding_replacement_is_function_local(tmp_path):
    disabled, requests = run_replay(tmp_path, 'without_task_grounding')
    assert requests[0]['response_format']['json_schema']['name'] == 'UnitActionEnvelope'
    packet = json.loads(requests[0]['messages'][1]['content'].split('\nJSON schema:\n')[0])
    assert packet['requirements'] == []
    assert disabled['trace'][0] == dict(stage='task_grounding_disabled', model_call=False)
    full, requests = run_replay(tmp_path, 'full')
    assert requests[0]['response_format']['json_schema']['name'] == 'Requirements'
    assert full['model_calls'] == 3


def test_execution_only_uses_last_proposal_call_without_certification(tmp_path):
    result, requests = run_replay(tmp_path, 'execution_only_acceptance', max_calls=2,
                                 answers=[REQUIREMENTS, proposal()])
    assert result['model_calls'] == 2 and result['accepted_units'] == 1
    assert result['status'] == 'accepted_execution_only' and result['verified_units'] == 0
    assert [p['response_format']['json_schema']['name'] for p in requests] == ['Requirements', 'UnitActionEnvelope']
    assert any(t['stage'] == 'execution_acceptance' and t['semantic_review'] is False for t in result['trace'])
    result, requests = run_replay(tmp_path, 'full', max_calls=2, answers=[REQUIREMENTS])
    assert len(requests) == 1 and result['status'] == 'budget_exhausted'


def test_independent_mode_keeps_original_before_and_latest_supported_delivery(tmp_path):
    result, requests = run_replay(tmp_path, 'without_incremental_update')
    actions = [t for t in result['trace'] if t['stage'] == 'unit_action']
    reviews = [t for t in result['trace'] if t['stage'] == 'unit_review']
    assert len(actions) == len(reviews) == 2
    assert all(t['before'] == ITEM['candidate_sql'] for t in actions + reviews)
    assert result['accepted_units'] == result['verified_units'] == 2
    assert result['final_sql'] == 'SELECT id FROM t ORDER BY id'
    packets = [json.loads(p['messages'][1]['content'].split('\nJSON schema:\n')[0]) for p in requests]
    assert set(packets[-1]['changes']) == {'output', 'ordering'}


def test_independent_mode_rereviews_with_new_observation(tmp_path):
    probe = dict(sql='SELECT count(*) FROM t', role='data_context', predicate='positive_count', meaning='Rows exist')
    def after_probe(packet):
        assert packet['observations'][0]['id'] == 'obs0'
        assert packet['observations'][0]['predicate_observed'] is True
        return review(packet)
    result, _ = run_replay(tmp_path, 'without_incremental_update', answers=[REQUIREMENTS, proposal(),
        lambda p: review(p, complete=False, judgment='unresolved', probes=[probe]), after_probe])
    assert result['status'] == 'verified' and result['model_calls'] == 4
    assert any(t['stage'] == 'unit_review_update' for t in result['trace'])
