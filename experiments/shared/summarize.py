"""Summarize fresh evaluation files; keep each run and its denominator visible."""
import argparse
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():p.error('Choose a new output file')
    records=[]
    for path in sorted(a.input.rglob('summary.json')):
        data=json.loads(path.read_text())
        if 'overall' not in data:continue
        records.append(dict(file=str(path.resolve()),metric=data.get('metric'),gold=data.get('gold'),**data['overall']))
    if not records:p.error('No evaluation summary.json files found')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(dict(runs=records,note='Per-run values only; group only matching dataset/method/gold/configuration before mean and sample SD.'),indent=2)+'\n')
    print(f'Saved {len(records)} scored runs: {a.output}')


if __name__=='__main__':main()
