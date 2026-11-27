"""Run PROVE, prepare databases, and independently score saved SQL."""
import argparse
import json
import os
from dataclasses import replace
from pathlib import Path

from prove.config import Settings, client_factory
from prove.data import benchmark, check_data, import_databases, load_items, sha256


def parser():
    root = argparse.ArgumentParser(prog='prove')
    commands = root.add_subparsers(dest='command', required=True)
    for name in ('check-data', 'prepare-data'):
        p = commands.add_parser(name)
        p.add_argument('--root', type=Path, default=Path.cwd())
        p.add_argument('--dataset', required=True)
        if name == 'prepare-data':
            p.add_argument('--from', dest='source', type=Path, required=True)
        else:
            p.add_argument('--deep', action='store_true')
    run = commands.add_parser('run')
    run.add_argument('--root', type=Path, default=Path.cwd())
    run.add_argument('--dataset')
    run.add_argument('--tasks', type=Path)
    run.add_argument('--candidates', type=Path)
    run.add_argument('--db-root', type=Path)
    run.add_argument('--dialect', choices=('sqlite', 'mysql', 'postgresql'), default=None)
    run.add_argument('--connections', type=Path, help='JSON mapping db_id to environment-variable name')
    run.add_argument('--settings', type=Path)
    run.add_argument('--output', type=Path, required=True)
    run.add_argument('--limit', type=int)
    run.add_argument('--resume', action='store_true')
    run.add_argument('--trace-mode', choices=('full', 'off'), default=None,
                     help='Save detailed trajectory (full, default) or omit trace/model_log/diagnosis (off); repair behavior is unchanged')
    run.add_argument('--method', default='prove', choices=('prove', 'efr', 'without_task_grounding',
        'without_low_cost_findings', 'without_adaptive_probes', 'execution_only_acceptance', 'without_incremental_update'))
    score = commands.add_parser('evaluate')
    score.add_argument('--cases', type=Path, required=True)
    score.add_argument('--gold', type=Path, required=True)
    score.add_argument('--db-root', type=Path)
    score.add_argument('--family', choices=('spider', 'bird'), default='spider')
    score.add_argument('--dialect', choices=('sqlite', 'mysql', 'postgresql'), default='sqlite')
    score.add_argument('--connections', type=Path)
    score.add_argument('--output', type=Path, required=True)
    score.add_argument('--workers', type=int, default=1)
    score.add_argument('--timeout', type=float, default=60)
    score.add_argument('--row-limit', type=int, default=100000)
    score.add_argument('--keep-distinct', action='store_true')
    demo = commands.add_parser('demo')
    demo.add_argument('--output', type=Path, required=True)
    return root


def execute(args):
    if args.command in ('check-data', 'prepare-data'):
        config = benchmark(args.root, args.dataset)
        result = import_databases(config, args.source) if args.command == 'prepare-data' else check_data(config, args.deep)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['ready'] else 1
    if args.command == 'demo':
        from prove.demo import run_demo
        print(json.dumps(run_demo(args.output), ensure_ascii=False, indent=2))
        return 0
    if args.command == 'evaluate':
        from prove.evaluation.runner import evaluate
        if not 1 <= args.workers <= 32 or args.timeout <= 0 or args.row_limit < 1:
            raise ValueError('Invalid evaluation bounds')
        print(json.dumps(evaluate(args.cases, args.gold, args.output, family=args.family,
            dialect=args.dialect, db_root=args.db_root,
            connections=json.loads(args.connections.read_text()) if args.connections else None,
            workers=args.workers, timeout=args.timeout, row_limit=args.row_limit, keep_distinct=args.keep_distinct), ensure_ascii=False, indent=2))
        return 0
    config = benchmark(args.root, args.dataset) if args.dataset else {}
    tasks = args.tasks or config.get('tasks')
    candidates = args.candidates or config.get('candidates')
    db_root = args.db_root or config.get('db_root')
    dialect = args.dialect or config.get('dialect', 'sqlite')
    if tasks is None:
        raise ValueError('Provide --dataset or --tasks')
    items = load_items(tasks, candidates)
    if args.limit is not None:
        if not 1 <= args.limit <= len(items):
            raise ValueError('--limit is outside dataset range')
        items = items[:args.limit]
    settings = Settings.load(args.settings)
    if args.trace_mode is not None:
        settings = replace(settings, trace_mode=args.trace_mode)
    connections = json.loads(args.connections.read_text()) if args.connections else {}
    database_identity = {}
    verify_native = None
    if dialect == 'sqlite':
        from prove.database import Database
        if db_root is None:
            raise ValueError('Provide --db-root')
        for name in sorted({r['db_id'] for r in items}):
            path = db_root/name/(name+'.sqlite')
            if not path.is_file():
                raise ValueError(f'Missing database {name}; run prepare-data/check-data')
            database_identity[name] = sha256(path)
        database_factory = lambda name: Database(db_root/name/(name+'.sqlite'), timeout=settings.query_timeout,
                                                 row_limit=settings.row_limit, max_calls=settings.max_db_calls,
                                                 max_evidence_bytes=settings.max_evidence_bytes)
    else:
        from prove.database import NativeDatabase, inspect_database
        from prove.native_execute import execute as native_execute
        from prove.snapshot import database_snapshot
        metadata = {}
        targets = {}
        for name in sorted({r['db_id'] for r in items}):
            variable = connections.get(name)
            if not isinstance(variable, str) or not os.environ.get(variable):
                raise ValueError(f'Missing connection environment variable for {name}')
            targets[name] = os.environ[variable]
            metadata[name] = inspect_database(dialect, targets[name])
            # Bind endpoint without storing a password or a password-derived hash.
            from urllib.parse import urlsplit
            target = urlsplit(targets[name])
            version = native_execute(dialect, targets[name], 'SELECT VERSION()', 30, 1)
            if version['status'] != 'ok':
                raise ValueError(f'Cannot read database version for {name}')
            database_identity[name] = dict(host=target.hostname, port=target.port, database=target.path,
                schema=repr(metadata[name]), version=version['rows'], content=database_snapshot(dialect, targets[name], metadata[name]))
        def verify_native():
            for name in targets:
                if repr(inspect_database(dialect, targets[name])) != database_identity[name]['schema'] or database_snapshot(dialect, targets[name], metadata[name]) != database_identity[name]['content']:
                    raise RuntimeError('Native database changed during the run; results require integrity review')
        database_factory = lambda name: NativeDatabase(dialect, targets[name], metadata[name], timeout=settings.query_timeout,
                                                       row_limit=settings.row_limit, max_calls=settings.max_db_calls,
                                                       max_evidence_bytes=settings.max_evidence_bytes)
    factory = client_factory(settings)
    repair_fn = None
    if args.method != 'prove':
        from prove.experiments.policies import repair as experiment_repair
        arm = 'iterative_repair' if args.method == 'efr' else args.method
        repair_fn = lambda item, db, client, **kw: experiment_repair(item, db, client, arm=arm, **kw)
    from prove.runtime.runner import run_items
    try:
        rows = run_items(items, args.output, settings, factory, database_factory,
            identity=dict(dataset=args.dataset, dialect=dialect, method=args.method, databases=database_identity,
                          model=os.environ['PROVE_MODEL'], base_url_sha256=__import__('hashlib').sha256(os.environ['PROVE_BASE_URL'].encode()).hexdigest()),
            repair_fn=repair_fn, resume=args.resume)
    finally:
        if verify_native:
            verify_native()
    print(json.dumps(dict(completed=len(rows), output=str(args.output)), ensure_ascii=False))
    return 0


def main():
    args = parser().parse_args()
    try:
        return execute(args)
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        # Driver errors can contain connection secrets; only controlled validation messages are printed.
        message = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
        parser().exit(2, f'prove: {message}\n')
