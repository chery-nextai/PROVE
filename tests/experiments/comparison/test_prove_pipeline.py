"""Exercise both dataset pipelines with separated trajectory and score storage."""
import json
from pathlib import Path
import pytest
from experiments.shared.repair_pipeline import parser, run_pipeline
from prove.data import benchmark, load_items
from prove.replay import replay_client

ROOT=Path(__file__).resolve().parents[3]




def test_plan_has_no_outputs_or_model_calls(project,monkeypatch):
    monkeypatch.setattr('prove.cli.client_factory',lambda *a:pytest.fail('Planning contacted model'))
    args=parser().parse_args(['--root',str(project),'--date','2026-11-26'])
    assert run_pipeline(args) is None
    assert not (project/'trajectories').exists()
    assert not (project/'experiments').exists()


@pytest.mark.parametrize('dataset,golds',[('spider',{'official','ts','chery'}),('bird-sqlite',{'official','chery'})])
@pytest.mark.integration()
def test_pipeline_repairs_scores_and_resumes(project,monkeypatch,dataset,golds):
    monkeypatch.setenv('PROVE_MODEL','offline-smoke')
    monkeypatch.setenv('PROVE_BASE_URL','https://offline.invalid')
    config=benchmark(ROOT,dataset);item=load_items(config['tasks'],config['candidates'])[0]
    answers=[dict(requirements=[dict(quote=item['question'],meaning='Answer supplied question',aspect='output',ambiguous=False)]),dict(action=dict(kind='finish'))]
    monkeypatch.setattr('prove.cli.client_factory',lambda settings:lambda:replay_client(answers,settings)[0])
    args=parser(dataset).parse_args(['--root',str(project),'--date','2026-11-26','--execute'])
    report=run_pipeline(args)
    scores=project/'experiments/comparison'/dataset/'prove/offline-smoke/2026-11-26'
    trace=project/'trajectories'/dataset/'prove/offline-smoke/2026-11-26'
    assert report['questions']==1 and set(report['scores'])==golds
    assert all(s['total']==1 and s['valid'] for s in report['scores'].values())
    assert json.loads((trace/'cases.jsonl').read_text())['model_log']
    assert (scores/'report.md').exists()
    assert all((scores/gold/'evaluation.jsonl').is_file() for gold in golds)
    assert not (scores/'repair').exists()
    with pytest.raises(ValueError,match='Pipeline exists'):run_pipeline(args)
    monkeypatch.setattr('prove.cli.client_factory',lambda settings:lambda:pytest.fail('Resume repeated inference'))
    args.resume=True
    assert run_pipeline(args)['scores']==report['scores']
    args.limit=2
    with pytest.raises(ValueError,match='identity changed'):run_pipeline(args)


def test_resume_requires_explicit_name(project,monkeypatch):
    monkeypatch.setenv('PROVE_MODEL','offline-smoke')
    args=parser().parse_args(['--root',str(project),'--resume','--execute'])
    with pytest.raises(ValueError,match='requires the original'):run_pipeline(args)


@pytest.mark.integration('spider')
def test_model_failure_is_not_reported_as_successful_smoke(project,monkeypatch):
    from urllib.error import URLError
    from prove.models import Client
    monkeypatch.setenv('PROVE_MODEL','unavailable-model')
    monkeypatch.setenv('PROVE_BASE_URL','https://offline.invalid')
    def failed_transport(*args,**kwargs):raise URLError('simulated timeout')
    monkeypatch.setattr('prove.cli.client_factory',lambda settings:lambda:Client('https://offline.invalid','test','',transport=failed_transport,max_calls=2))
    args=parser().parse_args(['--root',str(project),'--date','2026-11-26','--execute'])
    report=run_pipeline(args)
    assert not report['health']['technical_smoke_pass']
    assert report['health']['failures'][0]['kind']=='transport_error'
    assert all(s['valid'] for s in report['scores'].values())
