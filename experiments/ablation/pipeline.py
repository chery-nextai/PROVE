"""Run the ablation repair and evaluation pipeline.

Run from the repository root. Without --execute, print the plan. Defaults use small smoke runs; --full selects the full experiment scope. Model execution sends questions, schema and evidence to the configured endpoint and may incur costs. Without --resume, execution replaces the selected date cell and its trajectory. Use --resume only for an identical interrupted run; use another date to retain old results. Success: completed state, technical_smoke_pass=true and valid scores. See the directory README for data, model and output details.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/ablation/pipeline.py
    .venv/bin/python experiments/ablation/pipeline.py --execute
    .venv/bin/python experiments/ablation/pipeline.py --datasets spider --methods without_task_grounding without_adaptive_probes --execute
    .venv/bin/python experiments/ablation/pipeline.py --full --date YYYY-MM-DD --execute
    .venv/bin/python experiments/ablation/pipeline.py --help
"""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.shared.repair_pipeline import parser as repair_parser, run_pipeline

ROOT = Path(__file__).resolve().parents[2]
METHODS = ('prove', 'without_task_grounding', 'without_adaptive_probes', 'efr')


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--datasets', nargs='+', choices=('spider', 'bird-sqlite'), default=['spider', 'bird-sqlite'])
    p.add_argument('--methods', nargs='+', choices=METHODS, default=list(METHODS))
    p.add_argument('--date')
    scope = p.add_mutually_exclusive_group()
    scope.add_argument('--limit', type=int)
    scope.add_argument('--full', action='store_true')
    p.add_argument('--settings', type=Path, default=Path('configs/repair_settings.json'))
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--resume', action='store_true')
    p.add_argument('--execute', action='store_true')
    return p


def pipeline(args):
    if len(set(args.datasets)) != len(args.datasets) or len(set(args.methods)) != len(args.methods):
        raise ValueError('Duplicate datasets or methods')
    results = []
    for dataset in args.datasets:
        for method in args.methods:
            command = ['--root', str(args.root), '--settings', str(args.settings), '--workers', str(args.workers)]
            if args.date:
                command += ['--date', args.date]
            if args.full:
                command += ['--full']
            elif args.limit is not None:
                command += ['--limit', str(args.limit)]
            if args.resume:
                command += ['--resume']
            if args.execute:
                command += ['--execute']
            cell = repair_parser(dataset).parse_args(command)
            cell.method = method
            cell.score_root = args.root.resolve()/'experiments/ablation'
            try:
                report = run_pipeline(cell)
                results.append(dict(dataset=dataset, method=method, report=report,
                    success=report is None or (report['health']['technical_smoke_pass'] and all(s['valid'] for s in report['scores'].values()))))
            except Exception as exc:
                results.append(dict(dataset=dataset, method=method, success=False, error_type=type(exc).__name__))
                print(f'{dataset}/{method}: failed ({type(exc).__name__}); inspect retained run files.', flush=True)
    return results


def main(argv=None):
    p = parser()
    try:
        results = pipeline(p.parse_args(argv))
    except ValueError as exc:
        p.exit(2, str(exc)+'\n')
    if any(not r['success'] for r in results):
        p.exit(1, 'Some ablation cells failed; inspect saved reports.\n')


if __name__ == '__main__':
    main()
