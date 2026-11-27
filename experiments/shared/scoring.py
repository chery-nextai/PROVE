"""Score one saved run against separately selected gold sets; no model calls."""
import argparse
from pathlib import Path
import shlex
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from prove.data import benchmark

ROOT = Path(__file__).resolve().parents[2]
GOLD_DIRS = {'official': 'official_sql', 'ts': 'ts_sql', 'chery': 'chery_sql'}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--dataset', required=True)
    p.add_argument('--cases', type=Path, required=True)
    p.add_argument('--gold', nargs='+', choices=tuple(GOLD_DIRS), default=['official', 'chery'])
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--connections', type=Path)
    p.add_argument('--execute', action='store_true')
    args = p.parse_args(argv);root=args.root.resolve()
    def resolved(path):
        return path.resolve() if path.is_absolute() else root/path
    config = benchmark(root, args.dataset)
    dialect = config.get('dialect', 'sqlite')
    if dialect != 'sqlite' and args.connections is None:
        p.error('Native databases require --connections')
    if len(set(args.gold)) != len(args.gold):
        p.error('Duplicate gold selections would reuse output directories')
    commands = []
    for gold in args.gold:
        path = root/'evaluation/gold_sql'/GOLD_DIRS[gold]/f'{args.dataset}.jsonl'
        if not path.is_file():
            p.error(f'Gold is unavailable: {path}')
        cmd = [sys.executable, '-m', 'prove', 'evaluate', '--cases', str(resolved(args.cases)),
               '--gold', str(path), '--family', config['family'], '--dialect', dialect,
               '--db-root', str(config['db_root']), '--workers', str(args.workers),
               '--output', str(resolved(args.output)/gold)]
        if args.connections:
            cmd += ['--connections', str(resolved(args.connections))]
        commands.append(cmd)
    for cmd in commands:
        print(shlex.join(cmd), flush=True)
    if args.execute:
        for cmd in commands:
            subprocess.run(cmd, cwd=root, check=True)


if __name__ == '__main__':
    main()
