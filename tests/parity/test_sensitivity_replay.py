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

ROOT=Path(__file__).resolve().parents[2]


@pytest.mark.integration('spider')
def test_default_sensitivity_variant_preserves_real_replay():
    case=ROOT/'trajectories/spider_885'
    item=json.loads((case/'item.json').read_text());answers=json.loads((case/'responses.json').read_text())
    path=ROOT/'data/spider/database'/item['db_id']/(item['db_id']+'.sqlite')
    if not path.exists():
        import pytest
        pytest.skip('Prepared Spider database required for actual case replay')
    left,lt=replay_client(answers);right,rt=replay_client(answers)
    with patch('time.monotonic',return_value=123.0):
        a=repair(item,Database(path,max_calls=30),left)
        b=build_variant(Parameters()).repair(item,SampleDatabase(path,max_calls=30),right)
    assert lt.requests==rt.requests
    for key in ('trace','final_sql','status','model_calls','db_calls','tokens'):
        assert a[key]==b[key]

