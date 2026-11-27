import json
import re
from pathlib import Path

import pytest

from prove.config import Settings
from prove.runtime.runner import run_items


def test_trace_mode_controls_checkpoints_and_resume(tmp_path):
    item = dict(qid=0, db_id='db', question='Q', candidate_sql='SELECT 1', context={})
    def recorded(item, db, client, **kwargs):
        return dict(**item, final_sql='SELECT 2', status='verified', trace=[{'stage': 'checkpoint'}],
                    model_log=[{'response': 'recorded'}], diagnosis={'gates': []}, model_calls=2, db_calls=1)
    for mode in ('full', 'off'):
        folder = tmp_path/mode
        options = dict(identity={'model': 'offline'}, repair_fn=recorded)
        settings = Settings(trace_mode=mode, workers=1)
        rows = run_items([item], folder, settings, lambda: None, lambda _: None, **options)
        saved = json.loads((folder/'cases.jsonl').read_text())
        assert rows == [saved]
        assert all((key in saved) == (mode == 'full') for key in ('trace', 'model_log', 'diagnosis'))
        assert saved['model_calls'] == 2 and saved['final_sql'] == 'SELECT 2'
        # Simulate an interrupted run, retaining its on-disk checkpoint.
        (folder/'cases.jsonl').unlink()
        (folder/'progress').mkdir(exist_ok=True)
        (folder/'progress/0.json').write_text(json.dumps(saved))
        assert run_items([item], folder, settings, lambda: None, lambda _: None, resume=True, **options) == rows
        other = Settings(trace_mode='off' if mode == 'full' else 'full', workers=1)
        with pytest.raises(ValueError, match='identity changed'):
            run_items([item], folder, other, lambda: None, lambda _: None, resume=True, **options)
    with pytest.raises(ValueError, match='trace_mode'):
        Settings(trace_mode='invalid')


@pytest.mark.integration('spider')
def test_cli_trace_mode_preserves_real_repair_and_scoring(tmp_path, monkeypatch):
    from prove import cli
    from prove.evaluation.runner import evaluate
    from prove.replay import replay_client
    root = Path(__file__).resolve().parents[2]
    case = root/'trajectories/spider_885'
    dbroot = root/'data/spider/database'
    if not (dbroot/'network_1/network_1.sqlite').exists():
        pytest.skip('Prepare Spider databases to test real SQL replay')
    monkeypatch.setenv('PROVE_MODEL', 'offline-replay')
    monkeypatch.setenv('PROVE_BASE_URL', 'http://offline.invalid/v1')
    records, requests = [], []
    item = json.loads((case/'item.json').read_text())
    for mode in ('full', 'off'):
        client, transport = replay_client(json.loads((case/'responses.json').read_text()))
        monkeypatch.setattr(cli, 'client_factory', lambda settings: lambda: client)
        out = tmp_path/mode
        args = cli.parser().parse_args(['run', '--tasks', str(case/'item.json'), '--db-root', str(dbroot),
                                       '--trace-mode', mode, '--output', str(out)])
        assert cli.execute(args) == 0
        record = json.loads((out/'cases.jsonl').read_text())
        assert all((key in record) == (mode == 'full') for key in ('trace', 'model_log', 'diagnosis'))
        assert json.loads((out/'manifest.json').read_text())['settings']['trace_mode'] == mode
        gold = tmp_path/(mode+'-gold.jsonl')
        gold.write_text(json.dumps(dict(qid=item['qid'], db_id=item['db_id'],
                                       question=item['question'], gold_sql=record['final_sql'])))
        score = evaluate(out/'cases.jsonl', gold, tmp_path/(mode+'-score'), db_root=dbroot)
        assert score['valid'] and score['overall']['final_correct'] == 1
        records.append(record)
        requests.append(transport.requests)
    def without_timings(value):
        if isinstance(value, dict):
            return {k: without_timings(v) for k, v in value.items() if k != 'seconds'}
        if isinstance(value, list):
            return [without_timings(v) for v in value]
        if isinstance(value, str):
            try:
                return without_timings(json.loads(value))
            except (ValueError, TypeError):
                return re.sub(r'("seconds"\s*:\s*)[0-9.eE+\-]+', r'\g<1>0', value)
        return value
    assert without_timings(requests[0]) == without_timings(requests[1])
    assert {k: records[0][k] for k in ('final_sql', 'status', 'model_calls', 'db_calls')} == {
        k: records[1][k] for k in ('final_sql', 'status', 'model_calls', 'db_calls')}
