"""Run Spider dev PROVE repair and official / TS-SQL / Chery-SQL evaluation.

Defaults to a one-question smoke test. Calls the existing repair CLI and evaluator
in-process; gold is opened only after repair finishes. No scoring algorithm copy.
"""
import argparse
from collections import Counter
import json
import os
from datetime import datetime, date
from zoneinfo import ZoneInfo
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from prove import cli
from prove.data import benchmark, load_items, sha256
from prove.evaluation.runner import evaluate
from prove.runtime.runner import run_lock
from prove.runtime.storage import write_json

GOLDS = {'official': 'official_sql', 'ts': 'ts_sql', 'chery': 'chery_sql'}


def parser(dataset="spider"):
    if dataset not in ("spider", "cspider", "spider-dk", "spider-realistic", "spider-syn", "bird-sqlite", "bird-mysql", "bird-postgresql"):
        raise ValueError("Unsupported dataset pipeline")
    p = argparse.ArgumentParser(description=f"{dataset}: PROVE repair followed by independent gold evaluation")
    p.set_defaults(dataset=dataset)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--date', dest='run_name', default=None, help='Date folder YYYY-MM-DD; default: current date in Asia/Shanghai')
    scope = p.add_mutually_exclusive_group()
    scope.add_argument('--limit', type=int, default=None, help='First N frozen questions; default: 1')
    scope.add_argument('--full', action='store_true', help='All benchmark questions instead of default one-question smoke')
    p.add_argument('--settings', type=Path, default=Path('configs/repair_settings.json'))
    p.add_argument('--connections', type=Path, help='Native database JSON: db_id to environment-variable name')
    p.add_argument('--workers', type=int, default=1, help='Evaluation workers; repair workers come from settings')
    p.add_argument('--trace-mode', choices=('full', 'off'), default='full')
    p.add_argument('--resume', action='store_true', help='Continue identical repair/scoring stages')
    p.add_argument('--execute', action='store_true', help='Without this flag, print the plan only')
    return p


def run_pipeline(args):
    root = args.root.resolve()
    def absolute(path):
        return path.resolve() if path.is_absolute() else root/path
    from prove.data import valid_id
    model = os.environ.get('PROVE_MODEL')
    if args.execute and not model:
        raise ValueError('Set PROVE_MODEL and PROVE_BASE_URL before executing')
    # Keep the actual served model identity; make only its directory component safe.
    import re
    model_folder = re.sub(r'[^A-Za-z0-9._-]+', '_', model or 'configured-model').strip('.')
    valid_id(model_folder)
    if args.resume and not args.run_name:
        raise ValueError('--resume requires the original --date')
    run_name = args.run_name or datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
    if date.fromisoformat(run_name).isoformat() != run_name:
        raise ValueError('--date must be YYYY-MM-DD')
    method = getattr(args, 'method', 'prove')
    if method not in {'prove', 'without_task_grounding', 'without_adaptive_probes', 'efr'}:
        raise ValueError('Unsupported pipeline method')
    trajectory_root = getattr(args, 'trajectory_root', None) or root/'trajectories'
    repair_output = trajectory_root/args.dataset/method/model_folder/run_name
    score_root = getattr(args, 'score_root', None) or root/'experiments/comparison'
    output = score_root/args.dataset/method/model_folder/run_name
    settings = absolute(args.settings)
    dataset = args.dataset
    config = benchmark(root, dataset)
    limit = None if args.full else (args.limit if args.limit is not None else 1)
    items = load_items(config['tasks'], config['candidates'])
    if limit is not None and not 1 <= limit <= len(items):
        raise ValueError('limit must be between 1 and the dataset size')
    if not 1 <= args.workers <= 32:
        raise ValueError('workers must be between 1 and 32')
    expected = len(items) if limit is None else limit
    golds = GOLDS if dataset == 'spider' else {k: v for k, v in GOLDS.items() if k != 'ts'}
    connections = None
    connection_path = absolute(args.connections) if args.connections else None
    if config['dialect'] != 'sqlite':
        if connection_path is None:
            raise ValueError('Native dataset requires --connections')
        configured = json.loads(connection_path.read_text())
        selected = {r['db_id'] for r in items[:expected]}
        connections = {name: configured.get(name) for name in sorted(selected)}
        if any(not isinstance(v, str) or (args.execute and not os.environ.get(v)) for v in connections.values()):
            raise ValueError('Missing native connection environment variable')
    gold_paths = {name: root/'evaluation/gold_sql'/folder/f'{dataset}.jsonl' for name, folder in golds.items()}
    identity = dict(dataset=dataset, method=method, expected=expected, model=model,
                    date=run_name, repair_path=str(repair_output), score_path=str(output),
                    settings_sha256=sha256(settings), tasks_sha256=sha256(config['tasks']),
                    candidates_sha256=sha256(config['candidates']),
                    gold_sha256={name: sha256(path) for name, path in gold_paths.items()},
                    workers=args.workers, trace_mode=args.trace_mode,
                    connections_sha256=sha256(connection_path) if connection_path else None)
    print(json.dumps(dict(dataset=dataset, questions=expected, execute=args.execute,
                          model=model, date=run_name, repair=str(repair_output), scores={k: str(output/k) for k in golds}), indent=2), flush=True)
    if not args.execute:
        return None
    with run_lock(output):
        manifest = output/'pipeline.json'
        if manifest.exists():
            if not args.resume or json.loads(manifest.read_text())['identity'] != identity:
                raise ValueError('Pipeline exists or identity changed; use a new directory or identical --resume')
        else:
            if any(p.name != '.lock' for p in output.iterdir()):
                raise ValueError('Nonempty pipeline directory; choose a new output')
            write_json(manifest, dict(identity=identity, state='running'))
        if not (output/'summary.json').exists() and repair_output.exists() and not args.resume:
            raise ValueError('Trajectory output already exists; choose another date')
        command = ['run', '--root', str(root), '--dataset', dataset, '--method', method,
                   '--settings', str(settings), '--trace-mode', args.trace_mode,
                   '--output', str(repair_output)]
        if connection_path is not None:
            command += ['--connections', str(connection_path)]
        if limit is not None:
            command += ['--limit', str(limit)]
        if args.resume and (repair_output/'manifest.json').exists():
            command.append('--resume')
        try:
            # The original runner binds actual model, input SQL, database and implementation identity.
            cli.execute(cli.parser().parse_args(command))
            usage = json.loads((repair_output/'usage.json').read_text())
            if usage['completed'] != expected or usage['expected'] != expected:
                raise RuntimeError('Repair is incomplete; retained checkpoints, evaluation not started')
            cases = repair_output/'cases.jsonl'
            from prove.data import read_rows
            case_rows = read_rows(cases)
            failures = [dict(qid=r['qid'], status=r['status'], kind=r.get('failure_kind')) for r in case_rows
                        if r.get('failure_kind') or r['status'] in {'model_error', 'infrastructure_error', 'no_executable_output'}]
            health = dict(technical_smoke_pass=not failures, statuses=dict(Counter(r['status'] for r in case_rows)), failures=failures)
            # Scoring manifests bind the same saved prediction bytes; never score intermediate SQL.
            results = {}
            for name, gold in gold_paths.items():
                target = output/name
                if target.exists():
                    score_manifest = json.loads((target/'manifest.json').read_text())
                    summary_path = target/'summary.json'
                    hashes = score_manifest.get('input_hashes', {})
                    if (not args.resume or score_manifest.get('state') != 'completed'
                            or hashes.get(str(cases.resolve())) != sha256(cases)
                            or hashes.get(str(gold.resolve())) != sha256(gold)
                            or not summary_path.exists()):
                        raise ValueError('Scoring directory is incomplete or changed; keep it for inspection and choose a new output')
                    summary = json.loads(summary_path.read_text())
                else:
                    summary = evaluate(cases, gold, target, family=config['family'],
                                       db_root=config['db_root'], workers=args.workers,
                                       dialect=config['dialect'], connections=connections)
                if summary['overall']['total'] != expected:
                    raise RuntimeError('Scored question count differs from repair')
                results[name] = dict(valid=summary['valid'], **summary['overall'])
            report = dict(dataset=dataset, method=method, model=model, date=run_name, questions=expected,
                          trajectory_path=str(repair_output), repair_usage=usage, health=health,
                          scores=results, note='Smoke tests validate the pipeline, not benchmark accuracy.')
            write_json(output/'summary.json', report)
            lines = [f'# {dataset} / {method} repair and evaluation', '', f'Model: {model}', f'Run: {run_name}', f'Questions: {expected}', f'Trajectory: {repair_output}', f"Technical smoke passed: {health['technical_smoke_pass']}; statuses: {health['statuses']}", '',
                     '| Gold | Candidate EX | Final EX | Fixes | Regressions | Unscoreable |',
                     '| --- | ---: | ---: | ---: | ---: | ---: |']
            def percent(value):
                return 'N/A' if value is None else f'{100*value:.2f}%'
            for name, score in results.items():
                lines.append(f"| {name} | {percent(score['candidate_accuracy'])} | {percent(score['final_accuracy'])} | {score['fixes']} | {score['regressions']} | {score['unscoreable']} |")
            (output/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
            write_json(manifest, dict(identity=identity, state='completed', technical_smoke_pass=health['technical_smoke_pass'], valid=all(s['valid'] for s in results.values())))
            print('Completed. Report:', output/'report.md', flush=True)
            return report
        except Exception as exc:
            write_json(manifest, dict(identity=identity, state='failed', error_type=type(exc).__name__))
            raise


def main(argv=None, dataset="spider"):
    p = parser(dataset)
    args = p.parse_args(argv)
    try:
        report = run_pipeline(args)
        if report and (not report['health']['technical_smoke_pass'] or not all(s['valid'] for s in report['scores'].values())):
            p.exit(1, "Repair or evaluation failed technical checks; inspect the saved report.\n")
    except (ValueError, RuntimeError, OSError) as exc:
        p.exit(2, f'{dataset} pipeline: {exc if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__}\n')


if __name__ == '__main__':
    main()
