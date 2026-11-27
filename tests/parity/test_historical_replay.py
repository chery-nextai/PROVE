"""Replay the saved historical qid885 result against a local database."""
import json
from pathlib import Path
import pytest


@pytest.mark.integration('spider')
def test_historical_replay(tmp_path):
    from prove.database import Database
    from prove.pipeline import repair
    from prove.replay import replay_client
    root = Path(__file__).resolve().parents[2]
    example = root/'trajectories/spider_885'
    db_path = root/'data/spider/database/network_1/network_1.sqlite'
    if not db_path.exists():
        pytest.skip('Run prepare-data --dataset spider to enable actual qid885 replay')
    item = json.loads((example/'item.json').read_text())
    client, _ = replay_client(json.loads((example/'responses.json').read_text()))
    result = repair(item, Database(db_path,max_calls=30), client)
    expected = json.loads((example/'expected.json').read_text())
    assert {k:result[k] for k in expected} == expected

