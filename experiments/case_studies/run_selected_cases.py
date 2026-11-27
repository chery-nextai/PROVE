"""Run selected paper cases with a configured model. Results may differ from recorded examples.

Run from the repository root; see --help for required inputs. Execution may query local databases. Model runs require a configured endpoint and may incur costs; recorded replay does not contact a model.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/case_studies/run_selected_cases.py --datasets spider --output trajectories/case_studies/spider/new-run
"""
from pathlib import Path
import argparse,subprocess,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from prove.data import benchmark,load_items
from prove.runtime.storage import write_jsonl
from experiments.case_studies.export_repair_cases import SELECTED
ROOT=Path(__file__).resolve().parents[2]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--datasets',nargs='+',choices=tuple(SELECTED),default=list(SELECTED))
    p.add_argument('--connections',type=Path)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    if any(x in a.datasets for x in ('bird-mysql','bird-postgresql')) and not a.connections:p.error('Native cases require --connections')
    for ds in a.datasets:
        cfg=benchmark(ROOT,ds);rows=load_items(cfg['tasks'],cfg['candidates']);selected=[r for r in rows if r['qid'] in SELECTED[ds]]
        dest=a.output.resolve()/ds;tasks=dest/'inputs.jsonl'
        cmd=[sys.executable,'-m','prove','run','--tasks',str(tasks),'--db-root',str(cfg['db_root']),'--dialect',cfg.get('dialect','sqlite'),'--settings',str(ROOT/'configs/repair_settings.json'),'--output',str(dest/'run')]
        if a.connections:cmd+=['--connections',str(a.connections.resolve())]
        import shlex
        print(shlex.join(cmd),flush=True)
        if a.execute:
            if tasks.exists():raise ValueError('Inputs exist; choose a new output')
            write_jsonl(tasks,selected);subprocess.run(cmd,cwd=ROOT,check=True)


if __name__=='__main__':main()
