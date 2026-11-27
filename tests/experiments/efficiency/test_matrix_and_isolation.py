"""Independent checks for experiment isolation, replay parity and frozen matrices."""
import json
import pytest
from pathlib import Path
from unittest.mock import patch

from experiments.shared.sensitivity_parameters import Parameters
from experiments.shared.sensitivity_runtime import build_variant, SampleDatabase
from experiments.shared.sweep import plan
from prove.database import Database
from prove.pipeline import repair
from prove.replay import replay_client

ROOT=Path(__file__).resolve().parents[3]


def test_matrix_scope_and_order_frozen_from_cover():
    import hashlib
    expected=json.loads((ROOT/'docs/provenance/experiment_matrix_identity.json').read_text())
    for kind,count,requests in [('budget',1200,7680),('interactions',5880,47880)]:
        inputs,rows=plan(ROOT,kind)
        assert len(rows)==count
        assert sum(r['parameters']['max_llm_calls'] for r in rows)==requests
        assert len(inputs)==120
        identity=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
        assert identity==expected[kind]['rows_sha256']


def test_private_contracts_do_not_mutate_default_pipeline():
    from prove.contracts import Requirements,Action
    from prove.prompts import REQUIRE_SYSTEM
    original=(Requirements.model_json_schema(),Action.model_json_schema(),REQUIRE_SYSTEM)
    variant=build_variant(Parameters(probe_cap=4,requirement_cap=8))
    assert variant.Requirements.model_json_schema()['properties']['requirements']['maxItems']==8
    assert variant.Action.model_json_schema()['properties']['probes']['maxItems']==4
    assert (Requirements.model_json_schema(),Action.model_json_schema(),REQUIRE_SYSTEM)==original


@pytest.mark.integration('spider', 'bird-sqlite')
def test_sweep_smoke_writes_identity_bound_results(tmp_path,monkeypatch):
    import sys
    import experiments.shared.sweep as sweep
    inputs,rows=plan(ROOT,'budget');row=rows[0];item=inputs[row['dataset'],row['qid']]
    path=ROOT/'data'/row['dataset']/'database'/item['db_id']/(item['db_id']+'.sqlite')
    if not path.exists():
        import pytest
        pytest.skip('Prepared database required')
    answers=[dict(requirements=[dict(quote=item['question'],meaning='Answer the supplied question',aspect='output',ambiguous=False)]),dict(action=dict(kind='finish'))]
    monkeypatch.setenv('PROVE_MODEL','offline-test');monkeypatch.setenv('PROVE_BASE_URL','https://offline.invalid')
    monkeypatch.setattr(sweep,'client_factory',lambda settings:lambda:replay_client(answers,settings)[0])
    monkeypatch.setattr(sys,'argv',['run_budget.py','--output',str(tmp_path/'run'),'--execute','--limit','1'])
    sweep.main('budget')
    saved=json.loads((tmp_path/'run/cases.jsonl').read_text())
    assert saved['qid']==row['qid']
    assert saved['matrix_id']==row['id']
    assert saved['final_sql']==item['candidate_sql']
    assert json.loads((tmp_path/'run/completion.json').read_text())['completed']==1

