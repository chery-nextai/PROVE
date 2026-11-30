"""Check complete baseline pipeline against actual EFR and real gold scoring."""
import json
from pathlib import Path
import pytest
from experiments.comparison.pipeline_baselines import parser,pipeline
from prove.data import benchmark,load_items
from prove.replay import replay_client
ROOT=Path(__file__).resolve().parents[3]


@pytest.mark.integration('spider')
def test_efr_pipeline_preserves_method_trajectories(tmp_path,monkeypatch):
    for name in ('configs','data','evaluation'):(tmp_path/name).symlink_to(ROOT/name,target_is_directory=True)
    monkeypatch.setenv('PROVE_MODEL','offline-efr');monkeypatch.setenv('PROVE_BASE_URL','https://offline.invalid')
    item=load_items(benchmark(ROOT,'spider')['tasks'],benchmark(ROOT,'spider')['candidates'])[0]
    monkeypatch.setattr('topline.runtime.client_factory',lambda settings:lambda:replay_client([dict(sql=item['candidate_sql'])],settings)[0])
    args=parser().parse_args(['--root',str(tmp_path),'--datasets','spider','--methods','efr','--date','2026-11-26','--execute'])
    report=pipeline(args)[0]
    output=tmp_path/'experiments/comparison/spider/efr/offline-efr/2026-11-26'
    assert report['health']['technical_smoke_pass']
    assert len(report['scores'])==3
    assert all(s['valid'] and s['total']==1 for s in report['scores'].values())
    trajectory=tmp_path/'trajectories/spider/efr/offline-efr/2026-11-26'
    assert trajectory.is_dir()
    row=json.loads((output/'predictions.jsonl').read_text())
    assert not {'trace','model_log','diagnosis'}&row.keys()
    raw=json.loads((trajectory/'cases.jsonl').read_text())
    assert raw['trace'] and raw['model_log']
    (output/'stale.txt').write_text('old')
    assert pipeline(args)[0]['scores']==report['scores']
    assert not (output/'stale.txt').exists()
    args.resume=True
    monkeypatch.setattr('topline.runtime.client_factory',lambda settings:lambda:pytest.fail('Resume repeated inference'))
    assert pipeline(args)[0]['scores']==report['scores']
