"""Score all saved runs under a matrix using the one shared multi-gold wrapper."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.shared.scoring import main as score


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
    p.add_argument('--connections',type=Path)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args();paths=sorted(a.input.rglob('cases.jsonl'))
    datasets={p.stem for p in (a.root/'configs/benchmarks').glob('*.json')}
    if not paths:p.error('No cases.jsonl found')
    jobs=[]
    for path in paths:
        if 'inputs' in path.relative_to(a.input).parts:continue
        matches=[x for x in path.relative_to(a.input).parts if x in datasets]
        if len(matches)!=1:p.error('Expected exactly one dataset name in path: '+str(path))
        ds=matches[0];golds=['official','ts','chery'] if ds=='spider' else (['ts','chery'] if ds in {'cspider','spider-syn','spider-realistic','spider-dk'} else ['official','chery'])
        cmd=['--root',str(a.root),'--dataset',ds,'--cases',str(path.resolve()),'--gold',*golds,'--output',str((a.output/path.parent.relative_to(a.input)).resolve()),'--workers',str(a.workers)]
        if a.connections:cmd+=['--connections',str(a.connections.resolve())]
        if a.execute:cmd+=['--execute']
        jobs.append(cmd)
    for cmd in jobs:score(cmd)


if __name__=='__main__':main()
