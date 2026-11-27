"""Complete comparison matrix with separate repeats, failures and gold-only scoring."""
import json
import hashlib
import os
import time
from pathlib import Path

from prove.data import benchmark,sha256
from prove.evaluation.runner import evaluate
from prove.runtime.storage import read_jsonl,write_json
from prove.runtime.runner import run_lock,implementation_hash
from topline.analysis import compare_rows
from topline.protocol import prepare,METHODS,DATASETS
from topline.runtime import run,source_hash


def method_options(options,method,dataset):
    config=(options or {}).get(method)
    if isinstance(config,dict) and set(config)&set(DATASETS):
        if set(config)!=set(DATASETS):raise ValueError('Per-dataset method options must cover both datasets')
        return config[dataset]
    return config


def write_report(output, entries):
    lines=['# Fixed-candidate comparison', '',
        'Smoke results validate execution only; they are not full-benchmark conclusions. All repeats and failed runs are retained.', '',
        '| Dataset | Method | Repeat | State | Gold | Scored/total | Before EX | After EX | Fixes | Regressions | Model calls | DB calls |',
        '| --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for entry in entries:
        health=entry.get('health',{})
        for gold,score in (entry.get('scores') or {'—':{}}).items():
            overall=score.get('overall',{})
            pct=lambda key:'—' if overall.get(key) is None else f"{100*overall[key]:.2f}%"
            lines.append(f"| {entry['dataset']} | {entry['method']} | {entry['repeat']} | {entry['state']} | {gold} | "
                f"{overall.get('scoreable','—')}/{entry['expected']} | {pct('candidate_accuracy')} | {pct('final_accuracy')} | "
                f"{overall.get('fixes','—')} | {overall.get('regressions','—')} | {health.get('model_calls','—')} | {health.get('db_calls','—')} |")
    (Path(output)/'report.md').write_text('\n'.join(lines)+'\n')


def _execute(root,output,*,protocol='smoke',methods=None,settings=None,options=None,resume=False):
    root,output=Path(root).resolve(),Path(output).resolve()
    if protocol not in {'smoke','full'}:
        raise ValueError('Unknown protocol')
    methods=tuple(methods or METHODS)
    if not methods or len(set(methods))!=len(methods) or set(methods)-set(METHODS):
        raise ValueError('Expected unique known methods')
    repeats=1 if protocol=='smoke' else 3
    settings=Path(settings).resolve() if settings else root/'topline/configs'/('smoke.json' if protocol=='smoke' else 'full.json')
    gold_hashes={str(path.relative_to(root)):sha256(path) for path in [root/'evaluation/gold_sql/official_sql/spider.jsonl',root/'evaluation/gold_sql/ts_sql/spider.jsonl',root/'evaluation/gold_sql/official_sql/bird-sqlite.jsonl']}
    identity=dict(gold_sha256=gold_hashes,protocol=protocol,methods=list(methods),repeats=repeats,settings_sha256=sha256(settings),
                  options=options or {},topline_sha256=source_hash(),core_sha256=implementation_hash(),
                  model=os.environ.get('PROVE_MODEL') if any(m!='unchanged' for m in methods) else None,
                  base_url_sha256=hashlib.sha256(os.environ.get('PROVE_BASE_URL','').encode()).hexdigest()
                      if any(m!='unchanged' for m in methods) else None)
    output.mkdir(parents=True,exist_ok=True)
    manifest=output/'suite.json'
    if manifest.exists():
        if not resume or json.loads(manifest.read_text())!=identity:
            raise ValueError('Suite exists or identity changed; select a new output or identical --resume')
    elif any(path.name!='.lock' for path in output.iterdir()):
        raise ValueError('Nonempty suite output without identity')
    else:
        write_json(manifest,identity)
    inputs=output/'inputs'
    if not inputs.exists():prepare(root,inputs,protocol)
    frozen=json.loads((inputs/'manifest.json').read_text())
    for dataset in DATASETS:
        if sha256(inputs/(dataset+'.jsonl'))!=frozen['datasets'][dataset]['selected_sha256']:
            raise ValueError('Frozen suite inputs changed')
    rows=[]
    started=time.monotonic()
    for dataset in DATASETS:
        reference=None
        config=benchmark(root,dataset)
        for method in methods:
            for repeat in range(1,(1 if method=='unchanged' else repeats)+1):
                folder=output/dataset/method/f'r{repeat}'
                entry=dict(dataset=dataset,method=method,repeat=repeat,expected=frozen['datasets'][dataset]['count'])
                try:
                    health=run(root,dataset,method,inputs/(dataset+'.jsonl'),folder/'run',settings,
                        method_options(options,method,dataset),resume=resume and (folder/'run/manifest.json').exists())
                    cases=read_jsonl(folder/'run/cases.jsonl')
                    if reference is not None:compare_rows(reference,cases)
                    else:reference=cases
                    if health['completed']!=entry['expected']:
                        raise RuntimeError('Incomplete task coverage')
                    entry.update(state='completed',health=health,scores={})
                    for gold in (('ts','official') if dataset=='spider' else ('official',)):
                        scoring=folder/('score-'+gold)
                        if scoring.exists():
                            if not resume:raise ValueError('Existing scoring output')
                            score_manifest=json.loads((scoring/'manifest.json').read_text())
                            gold_path=root/'evaluation/gold_sql/ts_sql/spider.jsonl' if gold=='ts' else config['gold']
                            expected_hashes={str(p.resolve()):sha256(p) for p in [folder/'run/cases.jsonl',gold_path]}
                            if score_manifest.get('state')!='completed' or score_manifest.get('input_hashes')!=expected_hashes:
                                raise ValueError('Scoring identity/completion differs')
                            score=json.loads((scoring/'summary.json').read_text())
                        else:
                            path=root/'evaluation/gold_sql/ts_sql/spider.jsonl' if gold=='ts' else config['gold']
                            score=evaluate(folder/'run/cases.jsonl',path,scoring,family=config['family'],
                                db_root=config['db_root'],workers=2)
                        entry['scores'][gold]=score
                except (OSError,ValueError,RuntimeError,ImportError) as exc:
                    entry.update(state='blocked_or_failed',error_type=type(exc).__name__)
                    # Exception strings can contain endpoints; inspect private per-run logs.
                rows.append(entry)
                write_report(output,rows)
                write_json(output/'results.json',dict(entries=rows,seconds=time.monotonic()-started,
                    all_completed=all(r['state']=='completed' for r in rows),
                    all_technical_smoke_pass=all(r['state']=='completed' and r.get('health',{}).get('technical_smoke_pass',False)
                        and all(s.get('valid',False) for s in r.get('scores',{}).values()) for r in rows)))
    return json.loads((output/'results.json').read_text())


def execute(root,output,*,protocol='smoke',methods=None,settings=None,options=None,resume=False):
    source_root=Path(__file__).parent.resolve()
    resolved=Path(output).resolve()
    if resolved.is_relative_to(source_root) and not resolved.is_relative_to(source_root/'outputs'):
        raise ValueError('Outputs inside topline must use topline/outputs to preserve implementation identity')
    with run_lock(output):
        return _execute(root,output,protocol=protocol,methods=methods,settings=settings,options=options,resume=resume)
