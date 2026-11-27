"""Validate generalization matrix, real SQLite scoring, and native forwarding."""
import json
from pathlib import Path
import pytest
from experiments.shared.generalization_pipeline import GROUPS, parser, pipeline
from experiments.shared.repair_pipeline import parser as repair_parser, run_pipeline
from prove.data import benchmark, load_items
from prove.replay import replay_client

ROOT = Path(__file__).resolve().parents[3]


def test_native_snapshot_import_and_identifier_escaping():
    from prove.snapshot import quote, row_fingerprint
    assert quote('a`b', 'mysql') == '`a``b`'
    assert quote('a"b', 'postgresql') == '"a""b"'
    assert row_fingerprint([(1,), (2,)]) == row_fingerprint([(2,), (1,)])




@pytest.mark.parametrize('dataset', ['cspider', 'spider-dk', 'spider-realistic', 'spider-syn'])
@pytest.mark.integration()
def test_extended_sqlite_repair_and_real_scoring(project, monkeypatch, dataset):
    monkeypatch.setenv('PROVE_MODEL', 'offline-generalization')
    monkeypatch.setenv('PROVE_BASE_URL', 'https://offline.invalid')
    cfg = benchmark(ROOT, dataset)
    item = load_items(cfg['tasks'], cfg['candidates'])[0]
    answers = [dict(requirements=[dict(quote=item['question'], meaning='Answer question', aspect='output', ambiguous=False)]), dict(action=dict(kind='finish'))]
    monkeypatch.setattr('prove.cli.client_factory', lambda settings: lambda: replay_client(answers, settings)[0])
    args = repair_parser(dataset).parse_args(['--root', str(project), '--date', '2026-11-26', '--execute'])
    args.score_root = project/'experiments/generalization'/('languages' if dataset == 'cspider' else 'datasets')
    report = run_pipeline(args)
    assert (args.score_root/dataset/'prove/offline-generalization'/args.run_name/'report.md').is_file()
    assert not (project/'experiments/comparison').exists()
    assert report['health']['technical_smoke_pass']
    assert set(report['scores']) == {'official', 'chery'}
    assert all(s['valid'] and s['total'] == 1 for s in report['scores'].values())


def test_scale_matrix_uses_actual_profiles_and_restores_environment(project, monkeypatch):
    monkeypatch.setenv('PROVE_MODEL', 'original')
    for alias, prefix, model in [('14b', 'VLLM_QWEN3_14B', 'Qwen3-14B'), ('9b', 'VLLM_QWEN35_9B', 'Qwen35-9B')]:
        monkeypatch.setenv(prefix+'_MODEL_NAME', model)
        monkeypatch.setenv(prefix+'_MODEL_URL', 'https://offline.invalid')
    seen = []
    def fake(args):
        import os
        assert args.score_root == project/'experiments/generalization/model_scales'
        seen.append((args.dataset, os.environ['PROVE_MODEL']))
    monkeypatch.setattr('experiments.shared.generalization_pipeline.run_pipeline', fake)
    args = parser('model_scales').parse_args(['--root', str(project), '--datasets', 'spider', 'bird-sqlite'])
    results = pipeline(args, 'model_scales')
    assert len(results) == 4 and all(r['success'] for r in results)
    assert seen == [('spider', 'Qwen3-14B'), ('bird-sqlite', 'Qwen3-14B'), ('spider', 'Qwen35-9B'), ('bird-sqlite', 'Qwen35-9B')]
    import os
    assert os.environ['PROVE_MODEL'] == 'original'
    assert len(GROUPS['model_scales'][0]) == 8


def test_native_pipeline_forwards_dialect_and_private_mapping(project, monkeypatch):
    monkeypatch.setenv('PROVE_MODEL', 'native-offline')
    monkeypatch.setenv('PROVE_BASE_URL', 'https://offline.invalid')
    monkeypatch.setenv('PRIVATE_MYSQL_DB', 'mysql://private-not-recorded')
    mapping = project/'connections.json'
    mapping.write_text(json.dumps({'california_schools': 'PRIVATE_MYSQL_DB'}))
    def repair(args):
        assert str(mapping) == str(args.connections)
        args.output.mkdir(parents=True)
        cfg = benchmark(ROOT, 'bird-mysql')
        item = load_items(cfg['tasks'], cfg['candidates'])[0]
        item.update(final_sql=item['candidate_sql'], status='abstained', trace=[])
        (args.output/'cases.jsonl').write_text(json.dumps(item)+'\n')
        (args.output/'usage.json').write_text(json.dumps(dict(completed=1, expected=1)))
    monkeypatch.setattr('prove.cli.execute', repair)
    seen = []
    def score(*args, **kwargs):
        seen.append(kwargs)
        return dict(valid=True, overall=dict(total=1, candidate_accuracy=0, final_accuracy=0, fixes=0, regressions=0, unscoreable=0))
    monkeypatch.setattr('experiments.shared.repair_pipeline.evaluate', score)
    args = repair_parser('bird-mysql').parse_args(['--root', str(project), '--connections', str(mapping), '--execute'])
    assert run_pipeline(args)['health']['technical_smoke_pass']
    assert len(seen) == 2
    assert all(k['dialect'] == 'mysql' and k['connections'] == {'california_schools': 'PRIVATE_MYSQL_DB'} for k in seen)
    assert 'private-not-recorded' not in ''.join(p.read_text() for p in (project/'experiments').rglob('*.json'))
