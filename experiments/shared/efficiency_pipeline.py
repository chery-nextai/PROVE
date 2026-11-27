"""Orchestrate efficiency repair, independent scoring, statistics and full-sweep plots."""
import argparse
from collections import defaultdict
from datetime import datetime,date
from zoneinfo import ZoneInfo
import json,os,re
from pathlib import Path
from prove.data import read_rows,sha256,benchmark,valid_id
from prove.runtime.storage import write_json,write_jsonl
from prove.runtime.runner import run_lock
from prove.evaluation.runner import evaluate
from experiments.shared.repair_pipeline import parser as repair_parser,run_pipeline
from experiments.shared import sweep
from experiments.shared.report_resources import main as resources_report
from experiments.shared.plot_sweeps import main as plot

ROOT=Path(__file__).resolve().parents[2]


def parser(kind):
    p=argparse.ArgumentParser(description=f'{kind}: efficiency repair + scoring + analysis pipeline')
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--date')
    scope=p.add_mutually_exclusive_group()
    scope.add_argument('--full',action='store_true')
    scope.add_argument('--limit',type=int,help='Resources: questions per dataset; sweeps: matrix rows per dataset; default 1')
    p.add_argument('--settings',type=Path,default=Path('configs/repair_settings.json'))
    p.add_argument('--workers',type=int,default=1,help='Scoring workers; inference concurrency follows settings')
    if kind=='resources':
        p.add_argument('--datasets',nargs='+',choices=('spider','bird-sqlite'),default=['spider','bird-sqlite'])
        p.add_argument('--methods',nargs='+',choices=('prove','efr'),default=['prove','efr'])
    p.add_argument('--resume',action='store_true')
    p.add_argument('--execute',action='store_true')
    return p


def score_cell(root,rows,output,resume,workers):
    output.mkdir(parents=True,exist_ok=True)
    path=output/'predictions.jsonl'
    compact=[{k:r[k] for k in ('qid','db_id','question','candidate_sql','final_sql','status')} for r in rows]
    if path.exists():
        if not resume or read_rows(path)!=compact:raise ValueError('Existing predictions differ or resume not specified')
    else:write_jsonl(path,compact)
    ds=rows[0]['dataset'];cfg=benchmark(root,ds)
    golds={'official':'official_sql','chery':'chery_sql'}
    if ds=='spider':golds['ts']='ts_sql'
    scores={}
    for name,folder in golds.items():
        gold=root/'evaluation/gold_sql'/folder/f'{ds}.jsonl';target=output/name
        if target.exists():
            manifest=json.loads((target/'manifest.json').read_text())
            if not resume or manifest.get('state')!='completed' or any(manifest['input_hashes'].get(str(f.resolve()))!=sha256(f) for f in (path,gold)):
                raise ValueError('Existing score changed or incomplete; retained for inspection')
            result=json.loads((target/'summary.json').read_text())
        else:result=evaluate(path,gold,target,family=cfg['family'],db_root=cfg['db_root'],workers=workers)
        scores[name]=dict(valid=result['valid'],**result['overall'])
    return scores


def pipeline(args,kind):
    root=args.root.resolve()
    day=args.date or datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
    if date.fromisoformat(day).isoformat()!=day:raise ValueError('Date must be YYYY-MM-DD')
    if args.resume and not args.date:raise ValueError('Resume requires original --date')
    if args.limit is not None and args.limit<1:raise ValueError('Limit must be positive')
    if not 1<=args.workers<=32:raise ValueError('Invalid workers')
    model=os.environ.get('PROVE_MODEL')
    if args.execute and (not model or not os.environ.get('PROVE_BASE_URL')):raise ValueError('Configure PROVE_MODEL and PROVE_BASE_URL')
    model_folder=valid_id(re.sub(r'[^A-Za-z0-9._-]+','_',model or 'configured-model').strip('.'))
    settings=args.settings if args.settings.is_absolute() else root/args.settings
    if kind=='resources':
        if len(set(args.datasets))!=len(args.datasets) or len(set(args.methods))!=len(args.methods):raise ValueError('Duplicate datasets or methods')
        results=[]
        for ds in args.datasets:
            for method in args.methods:
                command=['--root',str(root),'--date',day,'--settings',str(settings),'--workers',str(args.workers)]
                command+=['--full'] if args.full else ['--limit',str(args.limit or 1)]
                if args.resume:command+=['--resume']
                if args.execute:command+=['--execute']
                cell=repair_parser(ds).parse_args(command);cell.method=method
                cell.score_root=root/'experiments/efficiency/resources'
                cell.trajectory_root=root/'trajectories/efficiency/resources'
                try:
                    report=run_pipeline(cell)
                    if report:
                        output=cell.score_root/ds/method/model_folder/day
                        statistics=output/'resources.json'
                        if statistics.exists():
                            previous=json.loads(statistics.read_text())['runs'][0]
                            if not args.resume or previous['source_sha256']!=sha256(Path(report['trajectory_path'])/'cases.jsonl'):raise ValueError('Resource source changed')
                        else:resources_report(['--runs',report['trajectory_path'],'--output',str(statistics)])
                        results.append(report)
                except Exception as exc:
                    results.append(dict(dataset=ds,method=method,error_type=type(exc).__name__,health=dict(technical_smoke_pass=False)))
        return results
    output=root/'experiments/efficiency'/kind/model_folder/day
    trajectory=root/'trajectories/efficiency'/kind/model_folder/day
    print(json.dumps(dict(kind=kind,model=model,date=day,execute=args.execute,trajectory=str(trajectory),scores=str(output),full=args.full),indent=2),flush=True)
    command=['--root',str(root),'--output',str(trajectory),'--settings',str(settings)]
    if not args.full:command+=['--smoke-per-dataset',str(args.limit or 1)]
    if args.resume:command+=['--resume']
    if args.execute:command+=['--execute']
    if not args.execute:
        sweep.main(kind,command);return []
    if args.full:
        from importlib.util import find_spec
        if find_spec('matplotlib') is None:raise ValueError('Full figure pipeline requires matplotlib')
    identity=dict(kind=kind,date=day,model=model,full=args.full,limit=args.limit,settings_sha256=sha256(settings),workers=args.workers)
    with run_lock(output):
        manifest=output/'pipeline.json'
        if manifest.exists():
            if not args.resume or json.loads(manifest.read_text())['identity']!=identity:raise ValueError('Output exists or configuration differs')
        elif any(p.name!='.lock' for p in output.iterdir()):raise ValueError('Output directory nonempty')
        write_json(manifest,dict(identity=identity,state='running'))
        try:
            sweep.main(kind,command)
            raw=trajectory/'cases.jsonl';rows=read_rows(raw)
            expected=json.loads((trajectory/'manifest.json').read_text())['rows']
            if len(rows)!=len(expected) or {r['matrix_id'] for r in rows}!={r['id'] for r in expected}:raise ValueError('Incomplete matrix')
            groups=defaultdict(list)
            for r in rows:groups[r['dataset'],r['arm']].append(r)
            cells=[]
            for (ds,arm),items in sorted(groups.items()):
                target=output/ds/arm
                scores=score_cell(root,items,target,args.resume,args.workers)
                failures=[dict(qid=r['qid'],status=r['status'],kind=r.get('failure_kind')) for r in items if r.get('failure_kind') or r['status'] in {'model_error','infrastructure_error','no_executable_output'}]
                cell=dict(dataset=ds,arm=arm,parameters=items[0]['sensitivity_parameters'],mean_db=sum(r['db_calls'] for r in items)/len(items),scores=scores,technical_smoke_pass=not failures,failures=failures)
                write_json(target/'summary.json',cell);cells.append(cell)
            selected=[dict(dataset=c['dataset'],arm=c['arm'],parameters=c['parameters'],mean_db=c['mean_db'],**c['scores']['ts' if c['dataset']=='spider' else 'official']) for c in cells]
            write_json(output/'cells.json',dict(kind=kind,cells=selected,source=str(trajectory),scope='original 60+60 exploratory protocol' if args.full else 'technical smoke only'))
            healthy=all(c['technical_smoke_pass'] for c in cells);valid=all(s['valid'] for c in cells for s in c['scores'].values())
            figures=output/'figures'
            if args.full and healthy and valid and not figures.exists():plot(['--cells',str(output/'cells.json'),'--output',str(figures)])
            summary=dict(kind=kind,full=args.full,instances=len(rows),trajectory_path=str(trajectory),source_sha256=sha256(raw),health=dict(technical_smoke_pass=healthy),valid=valid,cells=cells,figures='generated' if figures.exists() else 'not generated: smoke or technical failure')
            write_json(output/'summary.json',summary)
            lines=[f'# {kind} efficiency pipeline','','| Dataset | Configuration | Technical | Gold | Candidate EX | Final EX |','| --- | --- | --- | --- | ---: | ---: |']
            for c in cells:
                for gold,s in c['scores'].items():lines.append(f"| {c['dataset']} | {c['arm']} | {c['technical_smoke_pass']} | {gold} | {s['candidate_accuracy']} | {s['final_accuracy']} |")
            lines+=['',summary['figures'],'Smoke is not a paper figure. Full means the original 60 questions per dataset, not full benchmarks.']
            (output/'report.md').write_text('\n'.join(lines)+'\n')
            write_json(manifest,dict(identity=identity,state='completed',technical_smoke_pass=healthy,valid=valid))
            return [summary]
        except Exception as exc:
            write_json(manifest,dict(identity=identity,state='failed',error_type=type(exc).__name__));raise


def main(kind,argv=None):
    p=parser(kind)
    try:results=pipeline(p.parse_args(argv),kind)
    except (ValueError,RuntimeError,OSError) as exc:p.exit(2,f'Efficiency failed: {type(exc).__name__}; inspect retained files.\n')
    if any(not r['health']['technical_smoke_pass'] or not r.get('valid',True) or any(not s['valid'] for s in r.get('scores',{}).values()) for r in results):
        p.exit(1,'Some cells failed technical checks or scoring; inspect saved reports.\n')
