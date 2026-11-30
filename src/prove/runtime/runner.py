"""Concurrent per-task execution with atomic checkpoints and identity-bound resume."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import time
from tqdm import tqdm

from prove.runtime.storage import read_jsonl, write_json, write_jsonl, record_for_output


@contextmanager
def run_lock(folder):
    """OS lock is released on process death; the inert lock file may remain."""
    import fcntl
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder/'.lock').open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('Another process owns this run directory') from None
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def implementation_hash():
    root = Path(__file__).parents[1]
    digest = hashlib.sha256()
    for path in sorted(root.rglob('*.py')):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def run_items(items, output, settings, client_factory, database_factory, *, identity,
              repair_fn=None, resume=False):
    from prove.pipeline import repair
    repair_fn = repair_fn or repair
    output = Path(output)
    manifest = dict(kind='prove_repair', implementation_sha256=implementation_hash(),
                    settings=settings.public(), identity=identity,
                    tasks_sha256=hashlib.sha256(json.dumps(items, ensure_ascii=False, sort_keys=True).encode()).hexdigest())
    # Normalize tuples (e.g. native driver version rows) before resume comparison.
    manifest = json.loads(json.dumps(manifest, ensure_ascii=False))
    expected = {r['qid']: r for r in items}
    if len(expected) != len(items):
        raise ValueError('Duplicate task IDs')
    with run_lock(output):
        existing = output/'manifest.json'
        if existing.exists():
            if not resume:
                raise ValueError('Run exists; use --resume for the identical run')
            if json.loads(existing.read_text()) != manifest:
                raise ValueError('Run identity changed; choose a new output directory')
        else:
            if any(p.name != '.lock' for p in output.iterdir()):
                raise ValueError('Nonempty output without a manifest')
            write_json(existing, manifest)
        saved = read_jsonl(output/'cases.jsonl')
        saved += [json.loads(p.read_text()) for p in sorted((output/'progress').glob('*.json'))]
        by_id = {}
        for row in saved:
            qid = row.get('qid')
            if qid not in expected or any(row.get(k) != v for k, v in expected[qid].items()):
                raise ValueError('Checkpoint does not match frozen input')
            if not isinstance(row.get('final_sql'), str):
                raise ValueError('Invalid checkpoint')
            if qid in by_id and by_id[qid] != row:
                raise ValueError('Conflicting checkpoints')
            by_id[qid] = row
        pending_items = iter(r for r in items if r['qid'] not in by_id)
        started = time.monotonic()
        def execute(item):
            db = client = None
            stage = 'database_setup'
            try:
                db = database_factory(item['db_id'])
                stage = 'model_setup'
                client = client_factory()
                stage = 'repair'
                return repair_fn(item, db, client, max_rounds=settings.max_rounds)
            except Exception as exc:
                # Preserve task identity/accounting even when an injected backend fails unexpectedly.
                # The core handles its known failures and accepted checkpoints itself.
                return dict(**item, final_sql=item['candidate_sql'],
                    status='infrastructure_error' if stage == 'database_setup' else 'model_error',
                    failure_kind='unexpected_'+stage, error_type=type(exc).__name__, retryable=False,
                    execution_status='database_error' if stage == 'database_setup' else 'protocol_error',
                    repair_decision='abstained', trace=[dict(stage='failure', error_type=type(exc).__name__,
                        reason='Unexpected failure; no returned accepted checkpoint available')],
                    model_calls=getattr(client, 'calls', 0), db_calls=getattr(db, 'calls', 0),
                    tokens=getattr(client, 'tokens', {}), model_log=getattr(client, 'log', []),
                    usage_missing_calls=getattr(client, 'usage_missing_calls', getattr(client, 'calls', 0)))
        consecutive, stopped = {}, False
        failure = None
        label = 'Repair ' + '/'.join(str(identity[k]) for k in ('dataset', 'method') if k in identity)
        with tqdm(total=len(items), initial=len(by_id), desc=label.strip(), unit='case', dynamic_ncols=True) as progress, ThreadPoolExecutor(max_workers=settings.workers) as pool:
            pending = {pool.submit(execute, row) for _, row in zip(range(settings.workers), pending_items)}
            while pending:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    try:
                        row = future.result()
                    except Exception as exc:
                        # Never discard successful in-flight tasks or print raw driver secrets.
                        stopped = True
                        failure = type(exc).__name__
                        continue
                    row = record_for_output(row, settings.trace_mode)
                    by_id[row['qid']] = row
                    write_json(output/'progress'/f'{row["qid"]}.json', row)
                    progress.update(1)
                    if row.get('failure_kind', '').startswith('unexpected_'):
                        stopped = True
                        failure = row['error_type']
                    kind = row.get('failure_kind', row['status']) if row['status'] in {'model_error', 'infrastructure_error'} else None
                    consecutive = {kind: consecutive.get(kind, 0)+1} if kind else {}
                    stopped |= any(n >= max(5, settings.workers) for n in consecutive.values())
                    if not stopped:
                        next_item = next(pending_items, None)
                        if next_item is not None:
                            pending.add(pool.submit(execute, next_item))
        rows = [by_id[qid] for qid in sorted(by_id)]
        write_jsonl(output/'cases.jsonl', rows)
        unknown = sum(r.get('usage_missing_calls', r.get('model_calls', 0)) for r in rows)
        write_json(output/'usage.json', dict(completed=len(rows), expected=len(items), stopped=stopped,
            model_calls=sum(r.get('model_calls', 0) for r in rows), db_calls=sum(r.get('db_calls', 0) for r in rows),
            usage_missing_calls=unknown, tokens=None if unknown else {
                k: sum(r.get('tokens', {}).get(k, 0) for r in rows) for k in ('prompt_tokens', 'completion_tokens')},
            seconds=time.monotonic()-started, failure_type=failure))
        for path in (output/'progress').glob('*.json'):
            path.unlink()
        if stopped:
            raise RuntimeError('Run stopped after failures; completed cases saved. Check usage.json')
        return rows
