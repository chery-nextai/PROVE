"""Independent scoring of saved SQL, using unchanged upstream comparisons."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from tqdm import tqdm
from pathlib import Path

from prove.data import sha256, valid_id
from prove.evaluation.official import evaluate_pair, bird_functions
from prove.evaluation.summary import summarize, report
from prove.runtime.storage import write_json, write_jsonl, write_text


def native_pair(dialect, target, prediction, gold, *, timeout, row_limit):
    from prove.native_execute import execute
    log = []
    def run(sql, role):
        result = execute(dialect, target, sql, timeout, row_limit)
        log.append(dict(role=role, **{k: v for k, v in result.items() if k != 'rows'}))
        return result
    truth = run(gold, 'gold')
    if truth['status'] != 'ok':
        return dict(correct=None, status='infrastructure_error' if truth['status'] == 'infrastructure_error' else 'gold_error', executions=log)
    result = run(prediction, 'prediction') if prediction.strip() else {'status': 'empty'}
    if result['status'] in {'infrastructure_error', 'row_limit'}:
        return dict(correct=None, status='infrastructure_error' if result['status'] == 'infrastructure_error' else 'verification_incomplete', executions=log)
    try:
        correct = bool(bird_functions()['calculate_ex'](result['rows'], truth['rows'])) if result['status'] == 'ok' else False
    except TypeError:
        correct = False
        result['status'] = 'comparison_error'
    return dict(correct=correct, status='ok', prediction_status=result['status'], executions=log)


def evaluate(cases, gold, output, *, family='spider', dialect='sqlite', db_root=None,
             connections=None, workers=1, timeout=60, row_limit=100000, keep_distinct=False):
    output = Path(output)
    if family not in {'spider', 'bird'} or dialect not in {'sqlite', 'mysql', 'postgresql'}:
        raise ValueError('Unsupported evaluation family/dialect')
    if keep_distinct and family != 'spider':
        raise ValueError('keep_distinct is a Spider-only option')
    import hashlib
    hashes = {}
    def frozen_rows(path):
        path = Path(path).resolve()
        raw = path.read_bytes()
        hashes[str(path)] = hashlib.sha256(raw).hexdigest()
        text = raw.decode('utf-8')
        return json.loads(text) if text.lstrip().startswith('[') else [json.loads(x) for x in text.splitlines() if x.strip()]
    records = frozen_rows(gold)
    for record in records:
        valid_id(record['db_id'])
        if type(record['qid']) is not int or record['qid'] < 0 or not isinstance(record.get('gold_sql'), str) or not record['gold_sql'].strip():
            raise ValueError('Invalid gold record')
    expected = {r['qid']: r for r in records}
    if len(expected) != len(records):
        raise ValueError('Duplicate gold IDs')
    predictions = frozen_rows(cases)
    seen = set()
    for row in predictions:
        qid = row['qid']
        if qid in seen or qid not in expected or row['db_id'] != expected[qid]['db_id']:
            raise ValueError('Cases/gold alignment mismatch')
        if 'question' in row and row['question'] != expected[qid]['question']:
            raise ValueError('Cases/gold question mismatch')
        if not all(isinstance(row.get(k), str) for k in ('candidate_sql', 'final_sql')):
            raise ValueError('Expected saved candidate_sql and final_sql')
        seen.add(qid)
    if not predictions:
        raise ValueError('No predictions')
    if dialect != 'sqlite' and (family != 'bird' or not connections):
        raise ValueError('Native evaluation requires BIRD and connection configuration')
    if dialect == 'sqlite' and db_root is None:
        raise ValueError('SQLite evaluation requires db_root')
    if dialect != 'sqlite' and keep_distinct:
        raise ValueError('keep_distinct is a Spider-only option')
    if family == 'spider':
        from prove.evaluation.official import spider_module
        spider_module()
    import os
    targets = {name: os.environ[variable] for name, variable in (connections or {}).items()}
    selected_databases = sorted({r['db_id'] for r in predictions})
    def database_identity():
        if dialect == 'sqlite':
            return {name: dict(path=str((Path(db_root)/name/(name+'.sqlite')).resolve()),
                sha256=sha256(Path(db_root)/name/(name+'.sqlite')) if (Path(db_root)/name/(name+'.sqlite')).is_file() else None)
                for name in selected_databases}
        from prove.database import inspect_database
        from prove.snapshot import database_snapshot
        from prove.native_execute import execute
        from urllib.parse import urlsplit
        values = {}
        for name in selected_databases:
            if name not in targets:
                raise ValueError(f'Missing native connection for {name}')
            target = urlsplit(targets[name])
            tables = inspect_database(dialect, targets[name])
            version = execute(dialect, targets[name], 'SELECT VERSION()', 30, 1)
            if version['status'] != 'ok':
                raise ValueError(f'Cannot read native version for {name}')
            values[name] = dict(host=target.hostname, port=target.port, database=target.path,
                version=version['rows'], schema=repr(tables), content=database_snapshot(dialect, targets[name], tables))
        return values
    databases = database_identity()
    def score(row):
        truth = expected[row['qid']]
        def pair(sql):
            if dialect == 'sqlite':
                path = Path(db_root)/row['db_id']/(row['db_id']+'.sqlite')
                return evaluate_pair(family, [path], sql, truth['gold_sql'], timeout=timeout,
                                     row_limit=row_limit, keep_distinct=keep_distinct)
            return native_pair(dialect, targets[row['db_id']], sql, truth['gold_sql'], timeout=timeout, row_limit=row_limit)
        before = pair(row['candidate_sql'])
        after = before if row['candidate_sql'] == row['final_sql'] else pair(row['final_sql'])
        status = next((r['status'] for r in (before, after) if r['status'] != 'ok'), 'ok')
        return dict(qid=row['qid'], db_id=row['db_id'], difficulty=truth.get('difficulty', 'unknown'), status=status,
                    candidate_correct=before['correct'] if status == 'ok' else None,
                    final_correct=after['correct'] if status == 'ok' else None,
                    candidate_execution=before, final_execution=after)
    if any(sha256(path) != digest for path, digest in hashes.items()):
        raise ValueError('Evaluation inputs changed during preparation')
    try:
        output.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise ValueError('Evaluation output exists; choose a new directory') from None
    from prove.runtime.runner import implementation_hash
    import importlib.metadata
    import platform
    identity = dict(input_hashes=hashes, family=family, dialect=dialect, databases=databases,
        timeout=timeout, row_limit=row_limit, workers=workers, keep_distinct=keep_distinct,
        implementation_sha256=implementation_hash(), python=platform.python_version(),
        dependencies={name:importlib.metadata.version(name) for name in ['sqlparse','tqdm','func-timeout']},new_model_calls=0)
    write_json(output/'manifest.json', dict(**identity, state='running'))
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(score, item): index for index, item in enumerate(predictions)}
            rows = [None] * len(predictions)
            with tqdm(total=len(predictions), desc=f'Score {Path(gold).parent.name}', unit='case', dynamic_ncols=True) as progress:
                for future in as_completed(futures):
                    rows[futures[future]] = future.result()
                    progress.update(1)
        if any(sha256(path) != digest for path, digest in hashes.items()) or database_identity() != databases:
            raise ValueError('Evaluation inputs or database changed')
    except Exception as exc:
        write_json(output/'manifest.json', dict(**identity,state='failed',error_type=type(exc).__name__))
        raise
    try:
        summary = summarize(rows, metric='spider_official_single_db' if family == 'spider' else 'bird_minidev_ex',
                            gold=Path(gold).name, levels=sorted({r['difficulty'] for r in rows}))
        summary.update(scope=f'{len(predictions)}_of_{len(records)}', valid=all(r['status'] == 'ok' for r in rows), new_model_calls=0)
        write_jsonl(output/'evaluation.jsonl', rows)
        write_json(output/'summary.json', summary)
        write_text(output/'report.md', report(summary))
        write_json(output/'manifest.json', dict(**identity,state='completed'))
    except Exception as exc:
        write_json(output/'manifest.json', dict(**identity,state='failed',error_type=type(exc).__name__))
        raise
    return summary
