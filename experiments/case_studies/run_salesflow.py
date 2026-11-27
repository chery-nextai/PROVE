"""Run PROVE on a caller-provided isolated business SQLite snapshot. Production data is not bundled.

Run from the repository root; see --help for required inputs. Execution may query local databases. Model runs require a configured endpoint and may incur costs; recorded replay does not contact a model.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/case_studies/run_salesflow.py --tasks /path/to/tasks.jsonl --candidates /path/to/candidates.jsonl --db-root /path/to/isolated-sqlite-databases --output /path/to/new-salesflow-run
"""
import argparse
from pathlib import Path
import shlex,subprocess,sys
ROOT=Path(__file__).resolve().parents[2]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tasks',type=Path,required=True,help='Gold-free tasks.jsonl with question/context; metric definitions belong in context')
    p.add_argument('--candidates',type=Path,required=True)
    p.add_argument('--db-root',type=Path,required=True,help='Independent SQLite validation snapshot only')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    cmd=[sys.executable,'-m','prove','run','--tasks',str(a.tasks.resolve()),'--candidates',str(a.candidates.resolve()),'--db-root',str(a.db_root.resolve()),'--settings',str(ROOT/'configs/repair_settings.json'),'--output',str(a.output.resolve())]
    print(shlex.join(cmd))
    if a.execute:subprocess.run(cmd,cwd=ROOT,check=True)


if __name__=='__main__':main()
