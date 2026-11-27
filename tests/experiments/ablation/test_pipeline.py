"""Ablation routes all cells to isolated methods and real gold scoring."""
import json
from pathlib import Path
import pytest
from experiments.ablation.pipeline import parser, pipeline, METHODS
from prove.data import benchmark, load_items
from prove.replay import replay_client
ROOT = Path(__file__).resolve().parents[3]


def test_default_plan_is_eight_single_question_cells(tmp_path, monkeypatch):
    seen=[]
    def planned(cell):
        assert cell.score_root == tmp_path/'experiments/ablation'
        assert not cell.execute and not cell.full and cell.limit is None
        seen.append((cell.dataset,cell.method))
    monkeypatch.setattr('experiments.ablation.pipeline.run_pipeline',planned)
    results=pipeline(parser().parse_args(['--root',str(tmp_path)]))
    assert len(results)==8 and all(r['success'] for r in results)
    assert seen==[(ds,m) for ds in ('spider','bird-sqlite') for m in METHODS]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('method',METHODS)
@pytest.mark.integration('spider')
def test_actual_variant_and_scoring(tmp_path,monkeypatch,method):
    for name in ('configs','data','evaluation'):(tmp_path/name).symlink_to(ROOT/name,target_is_directory=True)
    monkeypatch.setenv('PROVE_MODEL','offline-ablation')
    monkeypatch.setenv('PROVE_BASE_URL','https://offline.invalid')
    cfg=benchmark(ROOT,'spider');item=load_items(cfg['tasks'],cfg['candidates'])[0]
    requirements=dict(requirements=[dict(quote=item['question'],meaning='Answer question',aspect='output',ambiguous=False)])
    answers=[dict(sql=item['candidate_sql'])] if method=='efr' else ([dict(action=dict(kind='finish'))] if method=='without_task_grounding' else [requirements,dict(action=dict(kind='finish'))])
    monkeypatch.setattr('prove.cli.client_factory',lambda settings:lambda:replay_client(answers,settings)[0])
    args=parser().parse_args(['--root',str(tmp_path),'--datasets','spider','--methods',method,'--date','2026-11-27','--execute'])
    result=pipeline(args)[0];assert result['success'],result
    target=tmp_path/'experiments/ablation/spider'/method/'offline-ablation/2026-11-27'
    assert (target/'report.md').is_file()
    assert json.loads((target/'pipeline.json').read_text())['identity']['method']==method
    trace=tmp_path/'trajectories/spider'/method/'offline-ablation/2026-11-27/cases.jsonl'
    assert json.loads(trace.read_text())['trace']
    assert not (tmp_path/'experiments/comparison').exists()
    args.resume=True
    monkeypatch.setattr('prove.cli.client_factory',lambda settings:lambda:pytest.fail('Repeated inference'))
    assert pipeline(args)[0]['success']
