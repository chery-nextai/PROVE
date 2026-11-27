"""Pair execution labels across gold versions by exact qid and saved SQL."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from prove.data import read_rows,sha256


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--official',type=Path,required=True,help='evaluation.jsonl')
    p.add_argument('--ts',type=Path,required=True)
    p.add_argument('--chery',type=Path,required=True)
    p.add_argument('--cases',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():p.error('Choose a new output file')
    sources={k:getattr(a,k) for k in ('official','ts','chery','cases')};aligned={}
    for name,path in sources.items():
        rows=read_rows(path);index={r['qid']:r for r in rows}
        if len(index)!=len(rows):raise ValueError('Duplicate qid: '+name)
        aligned[name]=index
    ids=set(aligned['cases'])
    if any(set(index)!=ids for index in aligned.values()):raise ValueError('Gold score qids must match saved predictions exactly')
    for name in ('official','ts','chery'):
        manifest_path=sources[name].parent/'manifest.json'
        manifest=json.loads(manifest_path.read_text())
        if manifest.get('state')!='completed' or manifest.get('input_hashes',{}).get(str(a.cases.resolve()))!=sha256(a.cases):
            raise ValueError('Score manifest does not bind the supplied cases: '+name)
    transitions=Counter();details=[]
    def label(row):
        if row['status']!='ok':return 'unscoreable'
        return f"{int(row['candidate_correct'])}->{int(row['final_correct'])}"
    for qid in sorted(ids):
        labels={name:label(aligned[name][qid]) for name in ('official','ts','chery')}
        transitions[tuple(labels.values())]+=1
        details.append(dict(qid=qid,labels=labels))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(dict(source_sha256={k:sha256(v) for k,v in sources.items()},transitions=[dict(official=k[0],ts=k[1],chery=k[2],count=n) for k,n in sorted(transitions.items())],cases=details,note='Label changes alone do not establish semantic correctness; score files must come from this same cases file.'),indent=2)+'\n')
    print(f'Paired {len(ids)} questions: {a.output}')


if __name__=='__main__':main()
