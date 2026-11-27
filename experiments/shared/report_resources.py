"""Compute final-case resource statistics with the historical lower-order P95."""
import argparse
import json
from pathlib import Path
import statistics
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from prove.data import read_rows,sha256


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runs',type=Path,nargs='+',required=True,help='Run directories containing cases.jsonl and usage.json')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(argv)
    if a.output.exists():p.error('Choose a new output')
    records=[]
    for folder in a.runs:
        rows=read_rows(folder/'cases.jsonl');usage=json.loads((folder/'usage.json').read_text())
        if usage['completed']!=usage['expected'] or len(rows)!=usage['expected']:raise ValueError('Incomplete run: '+str(folder))
        if any('seconds' not in r or 'model_calls' not in r or 'db_calls' not in r for r in rows):raise ValueError('Run lacks resource measurements')
        seconds=sorted(r['seconds'] for r in rows)
        records.append(dict(run=str(folder.resolve()),n=len(rows),source_sha256=sha256(folder/'cases.jsonl'),model_calls=statistics.mean(r['model_calls'] for r in rows),db_calls=statistics.mean(r['db_calls'] for r in rows),known_tokens=statistics.mean(sum((r.get('tokens') or {}).get(k,0) for k in ('prompt_tokens','completion_tokens')) for r in rows),usage_missing_calls=sum(r.get('usage_missing_calls',r['model_calls']) for r in rows),p50=statistics.median(seconds),p95_lower=seconds[int((len(seconds)-1)*.95)]))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(dict(runs=records,note='Same lower-order P95 as archived COVER tables. Final-case logs only; not a reconstruction of orphan/inflight HTTP requests. Group matching dataset/method/model only before averaging repeats.'),indent=2)+'\n')
    print('Saved',len(records),'run statistics:',a.output)


if __name__=='__main__':main()
