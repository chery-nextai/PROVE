"""Aggregate explicitly supplied matching evaluation runs; sample SD uses ddof=1."""
import argparse,json,statistics
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--summaries',nargs='+',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():p.error('Choose a new output')
    if len({x.resolve() for x in a.summaries})!=len(a.summaries):p.error('Duplicate run paths')
    rows=[json.loads(x.read_text()) for x in a.summaries]
    identities={(r['metric'],r['gold'],r['overall']['total'],r['overall']['scoreable'],r['overall']['candidate_correct']) for r in rows}
    if len(identities)!=1:p.error('Metric, gold, task counts or input accuracy differ')
    values=[100*r['overall']['final_accuracy'] for r in rows]
    result=dict(repeats=len(values),ex_per_run=values,mean=statistics.mean(values),sample_sd=statistics.stdev(values) if len(values)>1 else None,
                sources=[str(x.resolve()) for x in a.summaries],note='Verify identical model, method, candidates and settings from run manifests before pooling. One run has no estimable sample SD.')
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
