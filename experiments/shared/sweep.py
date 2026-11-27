"""Execute frozen exploratory question/configuration matrices from COVER.

Gold is loaded only by the separate scoring step. Dispatch order follows COVER's
counterbalanced rows. Fresh outputs are identity-bound and interrupted dispatch
requires explicit investigation rather than automatically repeating requests.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from prove.config import Settings,client_factory
from prove.data import benchmark,load_items,sha256
from prove.runtime.runner import implementation_hash,run_lock
from prove.runtime.storage import record_for_output,write_json,write_jsonl
from experiments.shared.sensitivity_parameters import Parameters,configurations,matrix_rows
from experiments.shared.budget_parameters import make_rows
from experiments.shared.sensitivity_runtime import build_variant,SampleDatabase,NoRetryClient

ROOT=Path(__file__).resolve().parents[2]


def plan(root,kind):
    selection=json.loads((root/'configs/experiments/exploratory_qids.json').read_text())
    inputs={}
    for ds,ids in selection['datasets'].items():
        cfg=benchmark(root,ds)
        frozen={r['qid']:r for r in load_items(cfg['tasks'],cfg['candidates'])}
        inputs.update({(ds,qid):frozen[qid] for qid in ids})
    if kind=='budget':
        rows=make_rows(inputs)
        for row in rows:
            row['parameters']=asdict(Parameters(max_rounds=row['proposal_attempts'],max_llm_calls=row['llm_cap'],max_db_calls=row['db_cap']))
    else:rows=matrix_rows(inputs,configurations())
    return inputs,rows


def main(kind, argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--settings',type=Path,default=ROOT/'configs/repair_settings.json')
    p.add_argument('--execute',action='store_true')
    p.add_argument('--resume',action='store_true')
    p.add_argument('--limit',type=int,help='First matrix rows for technical smoke only; not the figure protocol')
    p.add_argument('--smoke-per-dataset', type=int, help='First N matrix rows per dataset, preserving global submission order')
    a=p.parse_args(argv);root=a.root.resolve();inputs,rows=plan(root,kind)
    if a.smoke_per_dataset is not None:
        if a.smoke_per_dataset < 1:p.error('Invalid smoke size')
        counts={}
        selected=[]
        for row in rows:
            ds=row['dataset'];counts[ds]=counts.get(ds,0)+1
            if counts[ds]<=a.smoke_per_dataset:selected.append(row)
        rows=selected
    if a.limit is not None:
        if not 1<=a.limit<=len(rows):p.error('Invalid limit')
        rows=rows[:a.limit]
    print(json.dumps(dict(kind=kind,task_instances=len(rows),unique_questions=len({(r['dataset'],r['qid']) for r in rows}),maximum_requests=sum(r['parameters']['max_llm_calls'] for r in rows),execute=a.execute),indent=2),flush=True)
    if not a.execute:return
    if not os.environ.get('PROVE_MODEL') or not os.environ.get('PROVE_BASE_URL'):p.error('Configure PROVE_MODEL and PROVE_BASE_URL')
    settings=Settings.load(a.settings)
    db_paths={}
    for ds,qid in {(r['dataset'],r['qid']) for r in rows}:
        db_id=inputs[ds,qid]['db_id'];cfg=benchmark(root,ds)
        path=cfg['db_root']/db_id/(db_id+'.sqlite')
        manifest=json.loads(Path(cfg['manifest']).read_text())
        if sha256(path)!=manifest['databases'][db_id]['sha256']:raise ValueError('Database snapshot mismatch')
        db_paths[ds,db_id]=path
    identity=dict(kind=kind,model=os.environ['PROVE_MODEL'],base_url_sha256=hashlib.sha256(os.environ['PROVE_BASE_URL'].encode()).hexdigest(),settings=settings.public(),core_sha256=implementation_hash(),experiment_sha256=sha256(Path(__file__)),
                  runtime_sha256=sha256(Path(__file__).with_name('sensitivity_runtime.py')),rows=rows,inputs=inputs_to_rows(inputs,rows),database_sha256={f'{ds}/{db}':sha256(path) for (ds,db),path in db_paths.items()},
                  protocol='same frozen qids, configurations and submission order as COVER; configured concurrency; no request retries')
    with run_lock(a.output):
        manifest=a.output/'manifest.json'
        if manifest.exists():
            if not a.resume or json.loads(manifest.read_text())!=identity:raise ValueError('Run identity differs or output exists; select a new directory')
        else:
            if any(x.name!='.lock' for x in a.output.iterdir()):raise ValueError('Nonempty output')
            write_json(manifest,identity)
        # Compile private variants before worker threads start.
        for parameters in {tuple(sorted(r['parameters'].items())) for r in rows}:
            build_variant(Parameters(**dict(parameters)))
        def execute(row):
            dest=a.output/'cases'/row['dataset']/row['arm']/f"{row['qid']}.json"
            marker=dest.with_suffix('.started.json')
            if dest.exists():return
            if marker.exists():raise ValueError('Interrupted dispatch found; inspect before retry: '+str(marker))
            write_json(marker,dict(id=row['id'],at=time.time()))
            params=Parameters(**row['parameters'])
            cfg=replace(settings,max_rounds=params.max_rounds,max_llm_calls=params.max_llm_calls,max_db_calls=params.max_db_calls,max_tokens=params.max_tokens)
            client=NoRetryClient(client_factory(cfg)())
            item=inputs[row['dataset'],row['qid']]
            db=SampleDatabase(db_paths[row['dataset'],item['db_id']],timeout=cfg.query_timeout,row_limit=cfg.row_limit,max_calls=cfg.max_db_calls,sample_rows=params.sample_rows,max_evidence_bytes=cfg.max_evidence_bytes)
            result=build_variant(params).repair(item,db,client,max_rounds=params.max_rounds)
            result.update(dataset=row['dataset'],arm=row['arm'],repeat=1,sensitivity_parameters=row['parameters'],matrix_id=row['id'])
            write_json(dest,record_for_output(result,cfg.trace_mode))
        with ThreadPoolExecutor(max_workers=settings.workers) as pool:
            list(pool.map(execute, rows))
        cases=[json.loads(path.read_text()) for path in sorted((a.output/'cases').glob('*/*/*.json')) if not path.name.endswith('.started.json')]
        write_jsonl(a.output/'cases.jsonl',cases)
        write_json(a.output/'completion.json',dict(completed=len(cases),expected=len(rows),model_calls=sum(r['model_calls'] for r in cases),db_calls=sum(r['db_calls'] for r in cases)))
    print('Saved:',a.output,flush=True)


def inputs_to_rows(inputs,rows):
    return [dict(dataset=ds,**inputs[ds,qid]) for ds,qid in sorted({(r['dataset'],r['qid']) for r in rows})]
