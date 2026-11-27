"""Export selected paper cases from recorded trajectories. This does not create new repair evidence.

Run from the repository root; see --help for required inputs. Execution may query local databases. Model runs require a configured endpoint and may incur costs; recorded replay does not contact a model.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/case_studies/export_repair_cases.py --runs /path/to/runs.json --output /path/to/new-case-export
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from prove.data import read_rows,sha256

SELECTED={'spider':[820,499,566],'cspider':[54],'spider-syn':[7],'spider-realistic':[74],
          'spider-dk':[30],'bird-sqlite':[49,186],'bird-mysql':[72],'bird-postgresql':[12]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runs',type=Path,required=True,help='JSON mapping dataset to actual cases.jsonl')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();mapping=json.loads(a.runs.read_text());records=[]
    for ds,qids in SELECTED.items():
        if ds not in mapping:raise ValueError('Missing dataset: '+ds)
        path=Path(mapping[ds]);index={r['qid']:r for r in read_rows(path)}
        for qid in qids:
            row=index[qid]
            if not row.get('trace') or not row.get('model_log'):raise ValueError(f'{ds}/{qid}: full trajectory unavailable; compact predictions cannot prove probe narrative')
            records.append(dict(dataset=ds,source=str(path.resolve()),source_sha256=sha256(path),case=row))
    a.output.mkdir(parents=True,exist_ok=False)
    for item in records:
        ds=item['dataset'];qid=item['case']['qid'];dest=a.output/ds/f'{qid}.json';dest.parent.mkdir(exist_ok=True);dest.write_text(json.dumps(item,ensure_ascii=False,indent=2)+'\n')
    print('Exported',len(records),'cases; SQL/gold rescoring and narrative review are still required')


if __name__=='__main__':main()
