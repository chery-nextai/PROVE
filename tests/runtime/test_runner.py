import json
from pathlib import Path
import sqlite3

import pytest

from prove.config import Settings
from prove.data import benchmark, check_data, import_databases, load_items, sha256
from prove.runtime.runner import run_items


def test_resume_identity_and_checkpoint(tmp_path):
    items = [dict(qid=i, db_id='db', question='IDs', candidate_sql='SELECT 1', context={}) for i in range(3)]
    invoked = []
    def repair(item, db, client, **kwargs):
        invoked.append(item['qid'])
        return dict(**item, final_sql=item['candidate_sql'], status='abstained', model_calls=0, db_calls=0)
    settings = Settings(workers=1)
    options = dict(identity={'model': 'offline'}, repair_fn=repair)
    folder = tmp_path/'run'
    first = run_items(items, folder, settings, lambda: None, lambda _: None, **options)
    assert len(first) == 3
    run_items(items, folder, settings, lambda: None, lambda _: None, resume=True, **options)
    assert invoked == [0, 1, 2]
    with pytest.raises(ValueError, match='identity changed'):
        run_items(items[:1], folder, settings, lambda: None, lambda _: None, resume=True, **options)
    # Reconstruct a killed run with only a per-task checkpoint.
    saved = json.loads((folder/'cases.jsonl').read_text().splitlines()[0])
    (folder/'cases.jsonl').unlink()
    (folder/'progress').mkdir(exist_ok=True)
    (folder/'progress/0.json').write_text(json.dumps(saved))
    invoked.clear()
    run_items(items, folder, settings, lambda: None, lambda _: None, resume=True, **options)
    assert invoked == [1, 2]


def test_input_isolation(tmp_path):
    path = tmp_path/'tasks.jsonl'
    path.write_text(json.dumps(dict(qid=0, db_id='x', question='Q', candidate_sql='SELECT 1', gold_sql='SELECT 1')))
    with pytest.raises(ValueError, match='allow only'):
        load_items(path)
    path.write_text(json.dumps(dict(qid=0, db_id='../x', question='Q', candidate_sql='SELECT 1')))
    with pytest.raises(ValueError, match='identifier'):
        load_items(path)


def test_unexpected_failure_is_saved_and_not_retried(tmp_path):
    items = [dict(qid=i, db_id='db', question='IDs', candidate_sql='SELECT 1', context={}) for i in range(3)]
    calls = []
    def broken(item, db, client, **kw):
        calls.append(item['qid'])
        if item['qid'] == 1:
            raise RuntimeError('private backend detail')
        return dict(**item, final_sql='SELECT 1', status='abstained')
    settings = Settings(workers=1)
    out = tmp_path/'failed'
    kw = dict(identity={'model':'offline'}, repair_fn=broken)
    with pytest.raises(RuntimeError, match='completed cases saved'):
        run_items(items,out,settings,lambda:None,lambda _:None,**kw)
    saved = [json.loads(x) for x in (out/'cases.jsonl').read_text().splitlines()]
    failed = next(x for x in saved if x['qid']==1)
    assert failed['failure_kind']=='unexpected_repair'
    assert 'private backend detail' not in (out/'cases.jsonl').read_text()
    calls.clear()
    run_items(items,out,settings,lambda:None,lambda _:None,resume=True,**kw)
    assert calls == [2]


def test_all_frozen_benchmarks_and_chery():
    root = Path(__file__).resolve().parents[2]
    for path in (root/'configs/benchmarks').glob('*.json'):
        config = benchmark(root, path.stem)
        items = load_items(config['tasks'], config['candidates'])
        expected = json.loads(config['manifest'].read_text())
        assert len(items) == expected['count']
        assert sha256(config['tasks']) == expected['tasks_sha256']
        assert sha256(config['candidates']) == expected['normalized_candidates_sha256']
        gold = [json.loads(x) for x in config['gold'].read_text().splitlines()]
        assert [(x['qid'], x['db_id'], x['question']) for x in items] == [(x['qid'], x['db_id'], x['question']) for x in gold]
        chery = root/f'evaluation/gold_sql/chery_sql/{path.stem}.jsonl'
        if chery.exists():
            rows = [json.loads(x) for x in chery.read_text().splitlines()]
            assert [(x['qid'], x['db_id']) for x in rows] == [(x['qid'], x['db_id']) for x in items]
            assert all(x['selected_column'] == 'official_sql' for x in rows if x['review_status'] != 'selected_by_review_decision')


def test_database_import_hash_and_no_overwrite(tmp_path):
    source = tmp_path/'publisher';source.mkdir()
    db = source/'db.sqlite'
    with sqlite3.connect(db) as con:
        con.execute('CREATE TABLE t(id)')
    manifest = dict(count=1, tasks_sha256='', normalized_candidates_sha256='', databases={
        'db': dict(file='db/db.sqlite', source_path='archive/db.sqlite', bytes=db.stat().st_size, sha256=sha256(db))})
    tasks = tmp_path/'tasks';candidates = tmp_path/'candidates';mp = tmp_path/'manifest'
    tasks.write_text(json.dumps(dict(qid=0,db_id='db',question='Q')))
    candidates.write_text(json.dumps(dict(qid=0,db_id='db',candidate_sql='SELECT 1')))
    manifest.update(tasks_sha256=sha256(tasks), normalized_candidates_sha256=sha256(candidates))
    mp.write_text(json.dumps(manifest))
    config = dict(dataset='tiny', dialect='sqlite', tasks=tasks, candidates=candidates, db_root=tmp_path/'database', manifest=mp)
    assert not check_data(config)['ready']
    assert import_databases(config, source)['ready']
    assert not (config['db_root']/'db/db.sqlite').is_symlink()
    assert import_databases(config, source)['copied'] == []
    (config['db_root']/'db/db.sqlite').write_bytes(b'broken')
    with pytest.raises(ValueError, match='will not overwrite'):
        import_databases(config, source)


def test_constructed_loop_and_official_scoring(tmp_path):
    from prove.demo import run_demo
    from prove.evaluation.official import evaluate_pair
    output = tmp_path/'demo'
    assert run_demo(output)['model_requests_sent'] == 0
    case = json.loads((output/'case.json').read_text())
    db = output/'demo.sqlite'
    assert evaluate_pair('spider', [db], case['candidate_sql'], case['final_sql'])['correct'] is False
    assert evaluate_pair('spider', [db], case['final_sql'], case['final_sql'])['correct'] is True
    assert evaluate_pair('bird', [db], 'SELECT 1 UNION ALL SELECT 1', 'SELECT 1')['correct'] is True




def test_evaluation_reserves_output_and_records_database(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from prove.evaluation.runner import evaluate
    dbroot = tmp_path/'dbroot'
    folder = dbroot/'db';folder.mkdir(parents=True)
    with sqlite3.connect(folder/'db.sqlite') as con:
        con.execute('CREATE TABLE t(id)')
    cases = tmp_path/'cases';gold = tmp_path/'gold'
    cases.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',candidate_sql='SELECT 1',final_sql='SELECT 1')))
    gold.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',gold_sql='SELECT 1')))
    def score(*args, **kw):
        return dict(correct=True,status='ok')
    monkeypatch.setattr('prove.evaluation.runner.evaluate_pair',score)
    output = tmp_path/'score'
    def attempt():
        try:
            evaluate(cases,gold,output,db_root=dbroot)
            return True
        except ValueError as exc:
            assert 'output exists' in str(exc).lower()
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _:attempt(),range(2))) == [False,True]
    manifest = json.loads((output/'manifest.json').read_text())
    assert manifest['state']=='completed'
    assert manifest['databases']['db']['sha256']==sha256(folder/'db.sqlite')
    assert manifest['implementation_sha256']


def test_evaluation_detects_input_and_database_drift(tmp_path, monkeypatch):
    from prove.evaluation.runner import evaluate
    dbroot=tmp_path/'dbroot';folder=dbroot/'db';folder.mkdir(parents=True)
    db=folder/'db.sqlite'
    with sqlite3.connect(db) as con:con.execute('CREATE TABLE t(id)')
    cases=tmp_path/'cases';gold=tmp_path/'gold'
    cases.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',candidate_sql='SELECT 1',final_sql='SELECT 1')))
    gold.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',gold_sql='SELECT 1')))
    def score(*args, **kw):
        gold.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',gold_sql='SELECT 2')))
        with sqlite3.connect(db) as con:con.execute('INSERT INTO t VALUES (1)')
        return dict(correct=True,status='ok')
    monkeypatch.setattr('prove.evaluation.runner.evaluate_pair',score)
    output=tmp_path/'changed'
    with pytest.raises(ValueError,match='changed'):
        evaluate(cases,gold,output,db_root=dbroot)
    manifest=json.loads((output/'manifest.json').read_text())
    assert manifest['state']=='failed'
    assert manifest['input_hashes'][str(gold.resolve())]!=sha256(gold)


def test_seed_install_interruption_is_retryable(tmp_path, monkeypatch):
    import importlib.util
    path = Path(__file__).resolve().parents[2]/'scripts/download_bird_databases.py'
    spec = importlib.util.spec_from_file_location('seed_download',path)
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    source=tmp_path/'source';source.write_bytes(b'complete seed')
    destination=tmp_path/'database'/'seed'
    original=module.shutil.copyfileobj
    def interrupted(src,dst):
        dst.write(b'com')
        raise OSError('simulated disk full')
    with monkeypatch.context() as patch:
        patch.setattr(module.shutil,'copyfileobj',interrupted)
        with pytest.raises(OSError):module.install(source,destination)
    assert not destination.exists()
    assert not list(destination.parent.iterdir())
    module.install(source,destination)
    assert destination.read_bytes()==source.read_bytes()
    module.install(source,destination)
    source.write_bytes(b'different')
    with pytest.raises(RuntimeError,match='refusing overwrite'):module.install(source,destination)


def test_evaluation_report_failure_leaves_failed_manifest(tmp_path, monkeypatch):
    from prove.evaluation.runner import evaluate
    folder=tmp_path/'dbroot'/'db';folder.mkdir(parents=True)
    with sqlite3.connect(folder/'db.sqlite') as con:con.execute('CREATE TABLE t(id)')
    cases=tmp_path/'cases';gold=tmp_path/'gold'
    cases.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',candidate_sql='SELECT 1',final_sql='SELECT 1')))
    gold.write_text(json.dumps(dict(qid=0,db_id='db',question='Q',gold_sql='SELECT 1')))
    monkeypatch.setattr('prove.evaluation.runner.evaluate_pair',lambda *a,**kw:dict(correct=True,status='ok'))
    def fail_report(*args):raise OSError('simulated report failure')
    monkeypatch.setattr('prove.evaluation.runner.write_text',fail_report)
    output=tmp_path/'output'
    with pytest.raises(OSError):evaluate(cases,gold,output,db_root=folder.parent)
    assert json.loads((output/'manifest.json').read_text())['state']=='failed'


def test_repair_progress_counts_saved_cases_on_resume(tmp_path, monkeypatch):
    from tqdm import tqdm
    import io
    bars = []
    def progress(**kwargs):
        bar = tqdm(file=io.StringIO(), **kwargs)
        bars.append(bar)
        return bar
    monkeypatch.setattr('prove.runtime.runner.tqdm', progress)
    items = [dict(qid=i, db_id='db', question='Q', candidate_sql='SELECT 1') for i in range(3)]
    def repair(item, *args, **kwargs):
        return dict(**item, final_sql='SELECT 1', status='abstained')
    options = dict(identity={'dataset': 'test', 'method': 'prove'}, repair_fn=repair)
    run_items(items, tmp_path/'run', Settings(workers=2), lambda: None, lambda _: None, **options)
    assert bars[-1].total == 3 and bars[-1].n == 3
    run_items(items, tmp_path/'run', Settings(workers=2), lambda: None, lambda _: None, resume=True, **options)
    assert bars[-1].initial == 3 and bars[-1].n == 3
