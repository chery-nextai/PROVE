"""Plan or run paper experiments through the existing PROVE CLI."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ('spider', 'cspider', 'spider-syn', 'spider-dk', 'spider-realistic',
            'bird-sqlite', 'bird-mysql', 'bird-postgresql')
ABLATIONS = ('prove', 'without_task_grounding', 'without_adaptive_probes', 'efr')


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--suite', choices=('main', 'generalization', 'ablation'), required=True)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--datasets', nargs='+', choices=DATASETS)
    p.add_argument('--methods', nargs='+', choices=tuple(dict.fromkeys((*ABLATIONS, 'without_low_cost_findings', 'execution_only_acceptance', 'without_incremental_update'))))
    p.add_argument('--model-tag', required=True, help='Output label only; endpoint is configured via PROVE_* environment')
    p.add_argument('--settings', type=Path, default=Path('configs/repair_settings.json'))
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--repeats', type=int, default=1)
    p.add_argument('--limit', type=int)
    p.add_argument('--connections', type=Path)
    p.add_argument('--trace-mode', choices=('full', 'off'), default='full')
    p.add_argument('--resume', action='store_true')
    p.add_argument('--execute', action='store_true', help='Run commands; without this flag only print the plan')
    return p


def commands(args):
    if args.repeats < 1 or args.limit is not None and args.limit < 1:
        raise ValueError('repeats and limit must be positive')
    if not args.model_tag or args.model_tag in ('.', '..') or any(c in args.model_tag for c in '/\\'):
        raise ValueError('model-tag must be one directory name')
    datasets = args.datasets or (DATASETS if args.suite == 'generalization' else ('spider', 'bird-sqlite'))
    methods = args.methods or (ABLATIONS if args.suite == 'ablation' else ('prove',))
    if len(set(datasets)) != len(datasets) or len(set(methods)) != len(methods):
        raise ValueError('Duplicate datasets or methods would reuse output directories')
    if any(d in ('bird-mysql', 'bird-postgresql') for d in datasets) and args.connections is None:
        raise ValueError('Native databases require --connections (environment-variable mapping)')
    root = args.root.resolve()
    def resolved(path):
        return str(path.resolve() if path.is_absolute() else root/path)
    result = []
    for dataset in datasets:
        for method in methods:
            for repeat in range(1, args.repeats + 1):
                output = Path(resolved(args.output))/args.model_tag/dataset/method/f'r{repeat}'
                cmd = [sys.executable, '-m', 'prove', 'run', '--root', str(root),
                       '--dataset', dataset, '--method', method, '--settings', resolved(args.settings),
                       '--output', str(output), '--trace-mode', args.trace_mode]
                if args.limit is not None:
                    cmd += ['--limit', str(args.limit)]
                if dataset in ('bird-mysql', 'bird-postgresql'):
                    cmd += ['--connections', resolved(args.connections)]
                if args.resume:
                    cmd.append('--resume')
                result.append(cmd)
    return result


def main(argv=None):
    p = parser(); args = p.parse_args(argv)
    try:
        planned = commands(args)
    except ValueError as exc:
        p.error(str(exc))
    print(f'{len(planned)} runs; model endpoint: {os.environ.get("PROVE_MODEL", "UNSET")}; model-tag is only a label.', flush=True)
    for cmd in planned:
        print(shlex.join(cmd), flush=True)
    if args.execute:
        for cmd in planned:
            subprocess.run(cmd, cwd=args.root.resolve(), check=True)


if __name__ == '__main__':
    main()
