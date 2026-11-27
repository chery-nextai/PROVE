"""Validate registered task, candidate, gold and database identities. No model or native service calls.

Use --deep to hash database files. Native checks validate seed files, not running services. Success: ready=true with no alignment problems.

Examples (replace placeholder paths and dates):
    .venv/bin/python scripts/check_benchmarks.py
    .venv/bin/python scripts/check_benchmarks.py --datasets spider bird-sqlite
    .venv/bin/python scripts/check_benchmarks.py --deep
"""
import argparse,json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prove.data import benchmark,check_data,read_rows
from experiments.run import DATASETS


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--datasets',nargs='+',choices=DATASETS,default=list(DATASETS))
    p.add_argument('--deep',action='store_true')
    a=p.parse_args();reports=[]
    for ds in a.datasets:
        cfg=benchmark(a.root,ds);report=check_data(cfg,deep=a.deep)
        tasks={r['qid']:r for r in read_rows(cfg['tasks'])}
        for family in ('official_sql','ts_sql','chery_sql'):
            path=a.root/'evaluation/gold_sql'/family/f'{ds}.jsonl'
            if not path.exists():continue
            rows=read_rows(path)
            if len(rows)!=len(tasks) or {r['qid'] for r in rows}!=set(tasks):raise ValueError('Gold qid mismatch: '+str(path))
            if any(r['db_id']!=tasks[r['qid']]['db_id'] or r['question']!=tasks[r['qid']]['question'] for r in rows):raise ValueError('Gold/task mismatch: '+str(path))
        reports.append(report)
    print(json.dumps(reports,indent=2))
    if not all(r['ready'] for r in reports):raise SystemExit(1)


if __name__=='__main__':main()
