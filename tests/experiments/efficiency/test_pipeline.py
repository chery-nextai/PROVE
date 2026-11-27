import json
from pathlib import Path
import pytest
from experiments.shared.efficiency_pipeline import parser,pipeline
from experiments.shared.sweep import plan
from prove.replay import replay_client
ROOT=Path(__file__).resolve().parents[3]

@pytest.mark.parametrize('kind',['budget','interactions'])
@pytest.mark.integration('spider', 'bird-sqlite')
def test_sweep_pipeline_repairs_scores_and_resumes(tmp_path,monkeypatch,kind):
    for n in ('configs','data','evaluation','docs'):(tmp_path/n).symlink_to(ROOT/n,target_is_directory=True)
    inputs,rows=plan(ROOT,kind)
    def factory(settings):
        # Cases differ per dataset; use response quotes from the actual request.
        from prove.models import Client
        import io
        def transport(request,**kw):
            payload=json.loads(request.data);schema=payload['response_format']['json_schema']['name']
            packet=json.loads(payload['messages'][1]['content'].split('\nJSON schema:')[0])
            answer=dict(requirements=[dict(quote=packet['question'][:40],meaning='Answer question',aspect='output',ambiguous=False)]) if schema=='Requirements' else dict(action=dict(kind='finish'))
            return io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content=json.dumps(answer)))],usage=dict(prompt_tokens=1,completion_tokens=1))).encode())
        return lambda:Client('https://offline.invalid','offline','',transport=transport,max_calls=settings.max_llm_calls)
    monkeypatch.setenv('PROVE_MODEL','offline');monkeypatch.setenv('PROVE_BASE_URL','https://offline.invalid')
    monkeypatch.setattr('experiments.shared.sweep.client_factory',factory)
    args=parser(kind).parse_args(['--root',str(tmp_path),'--date','2026-11-27','--execute'])
    r=pipeline(args,kind)[0]
    assert r['instances']==2 and r['valid'] and r['health']['technical_smoke_pass']
    assert len(r['cells'])==2
    assert 'smoke' in r['figures']
    args.resume=True
    monkeypatch.setattr('experiments.shared.sweep.client_factory',lambda s:pytest.fail('Resume repeated inference'))
    assert pipeline(args,kind)[0]['source_sha256']==r['source_sha256']


@pytest.mark.integration('spider')
def test_resources_pipeline_collects_statistics(tmp_path,monkeypatch):
    for n in ('configs','data','evaluation'):(tmp_path/n).symlink_to(ROOT/n,target_is_directory=True)
    from prove.data import benchmark,load_items
    item=load_items(benchmark(ROOT,'spider')['tasks'],benchmark(ROOT,'spider')['candidates'])[0]
    monkeypatch.setenv('PROVE_MODEL','offline');monkeypatch.setenv('PROVE_BASE_URL','https://offline.invalid')
    answers=[dict(requirements=[dict(quote=item['question'],meaning='Answer',aspect='output',ambiguous=False)]),dict(action=dict(kind='finish'))]
    monkeypatch.setattr('prove.cli.client_factory',lambda settings:lambda:replay_client(answers,settings)[0])
    args=parser('resources').parse_args(['--root',str(tmp_path),'--date','2026-11-27','--datasets','spider','--methods','prove','--execute'])
    result=pipeline(args,'resources')[0]
    assert result['health']['technical_smoke_pass']
    stats=tmp_path/'experiments/efficiency/resources/spider/prove/offline/2026-11-27/resources.json'
    assert json.loads(stats.read_text())['runs'][0]['n']==1
