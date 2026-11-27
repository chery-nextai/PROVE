"""四种对照方法：固定候选修复与评估一体化入口。

用途：运行 MapleDoctor(maple)、PV-SQL(pv_sql)、Self-Refine(self_refine)、EFR(efr)，
不运行 PROVE。默认四种方法 × Spider dev/BIRD SQLite，各前1题，共8个组合。
--methods、--datasets 可筛选；Spider评分official/ts/chery，BIRD评分official/chery。
模型：从已导出的 PROVE_MODEL、PROVE_BASE_URL、PROVE_API_KEY 读取；
没有 --models 或 --env-file 参数，不自动固定为27B。环境变量示例见 .env.example。
完整过程记录按各方法实际实现保存；Maple规则分支可能无模型日志。

所有命令先在 PROVE 根目录执行。以下相对路径均相对于该目录。
风险：加 --execute 才真实调用模型，发送题目/schema/证据并产生费用；
不加 --execute 仅查看计划。默认每组合前1题、运行1次；--full 才全量。
--date YYYY-MM-DD 默认北京时间当天；全量须选择未占用日期，不能覆盖冒烟结果。
同配置中断续跑：原命令保留原 --date，增加 --resume。
成功标志：评分目录 pipeline.json 中 state=completed、technical_smoke_pass=true、
valid=true；report.md 查看准确率。可评分的回退结果不代表修复成功。
轨迹统一在 trajectories/<dataset>/<method>/<实际模型>/<日期>/。

只测EFR、Spider（普通PROVE环境）：
    .venv/bin/python experiments/comparison/pipeline_baselines.py --datasets spider --methods efr --execute
默认全部组合（含Maple，使用已准备的独立依赖环境）：
    topline/.cache/maple-venv/bin/python experiments/comparison/pipeline_baselines.py --execute
全量全部组合（YYYY-MM-DD 替换成未占用日期）：
    topline/.cache/maple-venv/bin/python experiments/comparison/pipeline_baselines.py --full --date YYYY-MM-DD --execute
参数说明：
    .venv/bin/python experiments/comparison/pipeline_baselines.py --help
Maple须事先按 topline/README.md 准备模型缓存、检索库及独立环境；资源配置位于
configs/experiments/baseline_resources.json，不自动下载或模拟资源。
评分：experiments/comparison/<dataset>/<method>/<实际模型>/<日期>/。
"""
import argparse
from dataclasses import replace
from datetime import datetime,date
from zoneinfo import ZoneInfo
import json,os,re,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from prove.config import Settings
from prove.data import benchmark,load_items,sha256,read_rows,valid_id
from prove.evaluation.runner import evaluate
from prove.runtime.runner import run_lock
from prove.runtime.storage import write_json,write_jsonl
from topline.runtime import run

METHODS=('maple','pv_sql','self_refine','efr')


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--datasets',nargs='+',choices=('spider','bird-sqlite'),default=['spider','bird-sqlite'])
    p.add_argument('--methods',nargs='+',choices=METHODS,default=list(METHODS))
    p.add_argument('--date',default=None)
    scope=p.add_mutually_exclusive_group()
    scope.add_argument('--limit',type=int,default=None)
    scope.add_argument('--full',action='store_true')
    p.add_argument('--settings',type=Path,default=Path('configs/repair_settings.json'))
    p.add_argument('--options',type=Path,default=Path('configs/experiments/baseline_resources.json'))
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--resume',action='store_true')
    p.add_argument('--execute',action='store_true')
    return p


def pipeline(a):
    root=a.root.resolve()
    def absolute(path):return path.resolve() if path.is_absolute() else root/path
    if len(set(a.datasets))!=len(a.datasets) or len(set(a.methods))!=len(a.methods):raise ValueError('Duplicate datasets or methods')
    model=os.environ.get('PROVE_MODEL')
    if a.execute and not model:raise ValueError('Configure PROVE_MODEL and PROVE_BASE_URL')
    model_folder=valid_id(re.sub(r'[^A-Za-z0-9._-]+','_',model or 'configured-model').strip('.'))
    day=a.date or datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
    if date.fromisoformat(day).isoformat()!=day:raise ValueError('--date must be YYYY-MM-DD')
    if a.resume and not a.date:raise ValueError('--resume requires the original --date')
    if not 1<=a.workers<=32:raise ValueError('workers must be between 1 and 32')
    settings=replace(Settings.load(absolute(a.settings)),trace_mode='full')
    options=json.loads(absolute(a.options).read_text()) if 'maple' in a.methods else {}
    jobs=[]
    for ds in a.datasets:
        cfg=benchmark(root,ds);items=load_items(cfg['tasks'],cfg['candidates'])
        limit=len(items) if a.full else (1 if a.limit is None else a.limit)
        if not 1<=limit<=len(items):raise ValueError('Invalid limit')
        for method in a.methods:
            output=root/'experiments/comparison'/ds/method/model_folder/day
            selected=options.get(method,{})
            if set(selected)&{'spider','bird-sqlite'}:selected=selected[ds]
            if method=='maple' and not {'path','model_cache'}<=selected.keys():raise ValueError('Maple resource options are required')
            jobs.append((ds,method,cfg,items[:limit],selected,output))
    print(json.dumps(dict(execute=a.execute,model=model,date=day,runs=[dict(dataset=ds,method=m,questions=len(items),output=str(out)) for ds,m,c,items,opts,out in jobs]),indent=2),flush=True)
    if not a.execute:return []
    # Audit resource readiness before spending model calls on any method.
    if 'maple' in a.methods:
        from importlib.util import find_spec
        if any(find_spec(n) is None for n in ('qdrant_client','fastembed','spacy','en_core_web_sm')):
            raise ValueError('Maple requires its isolated environment: topline/.cache/maple-venv/bin/python')
        for ds,m,c,items,opts,out in jobs:
            if m=='maple' and any(not absolute(Path(opts[k])).is_dir() for k in ('path','model_cache')):
                raise ValueError('Maple prepared resources are missing')
    reports=[]
    for ds,method,cfg,items,selected,output in jobs:
        golds={'official':'official_sql','chery':'chery_sql'}
        if ds=='spider':golds={'official':'official_sql','ts':'ts_sql','chery':'chery_sql'}
        gold_paths={k:root/'evaluation/gold_sql'/v/f'{ds}.jsonl' for k,v in golds.items()}
        trajectory=root/'trajectories'/ds/method/model_folder/day
        identity=dict(dataset=ds,method=method,model=model,date=day,settings=settings.public(),options=selected,
                      tasks_sha256=sha256(cfg['tasks']),candidates_sha256=sha256(cfg['candidates']),limit=len(items),workers=a.workers,
                      gold_sha256={k:sha256(v) for k,v in gold_paths.items()},trajectory_path=str(trajectory))
        with run_lock(output):
            manifest=output/'pipeline.json'
            if manifest.exists():
                if not a.resume or json.loads(manifest.read_text())['identity']!=identity:raise ValueError('Pipeline exists or identity differs; no overwrite')
            else:
                if any(p.name!='.lock' for p in output.iterdir()):raise ValueError('Output directory is nonempty')
                write_json(manifest,dict(identity=identity,state='running'))
            try:
                inputs=output/'inputs.jsonl';setting_path=output/'settings.json'
                if inputs.exists() and read_rows(inputs)!=items:raise ValueError('Frozen inputs changed')
                if not inputs.exists():write_jsonl(inputs,items)
                write_json(setting_path,settings.public())
                health=run(root,ds,method,inputs,trajectory,setting_path,selected or None,resume=a.resume and (trajectory/'manifest.json').exists())
                usage=json.loads((trajectory/'usage.json').read_text())
                if usage['completed']!=len(items) or usage['expected']!=len(items):raise RuntimeError('Incomplete repair; evaluation stopped')
                # Keep only minimal prediction fields in the public result file.
                raw=trajectory/'cases.jsonl';rows=read_rows(raw)
                predictions=output/'predictions.jsonl'
                compact=[{k:r[k] for k in ('qid','db_id','question','candidate_sql','final_sql','status') if k in r} for r in rows]
                write_jsonl(predictions,compact)
                scores={}
                for gold,path in gold_paths.items():
                    target=output/gold
                    if target.exists():
                        sm=json.loads((target/'manifest.json').read_text())
                        if not a.resume or sm.get('state')!='completed' or sm['input_hashes'].get(str(predictions.resolve()))!=sha256(predictions) or sm['input_hashes'].get(str(path.resolve()))!=sha256(path):
                            raise ValueError('Existing score is incomplete or changed; retained for inspection')
                        result=json.loads((target/'summary.json').read_text())
                    else:result=evaluate(predictions,path,target,family=cfg['family'],db_root=cfg['db_root'],workers=a.workers)
                    scores[gold]=dict(valid=result['valid'],**result['overall'])
                summary=dict(dataset=ds,method=method,model=model,date=day,questions=len(items),trajectory_path=str(trajectory),health=health,usage=usage,scores=scores)
                write_json(output/'summary.json',summary)
                lines=[f'# {method} / {ds} / {model} / {day}','','| Gold | 候选EX | 修复后EX | 修复数 | 退化数 | 不可评分 |','| --- | ---: | ---: | ---: | ---: | ---: |']
                for gold,s in scores.items():
                    pct=lambda v:'N/A' if v is None else f'{100*v:.2f}%'
                    lines.append(f"| {gold} | {pct(s['candidate_accuracy'])} | {pct(s['final_accuracy'])} | {s['fixes']} | {s['regressions']} | {s['unscoreable']} |")
                lines+=['',f"Technical smoke: {health['technical_smoke_pass']}; model calls: {health['model_calls']}; DB calls: {health['db_calls']}."]
                (output/'report.md').write_text('\n'.join(lines)+'\n')
                write_json(manifest,dict(identity=identity,state='completed',technical_smoke_pass=health['technical_smoke_pass'],valid=all(s['valid'] for s in scores.values())))
                reports.append(summary)
                print('Completed:',output/'report.md',flush=True)
            except Exception as exc:
                write_json(manifest,dict(identity=identity,state='failed',error_type=type(exc).__name__))
                raise
    return reports


def main(argv=None):
    p=parser();a=p.parse_args(argv)
    try:
        reports=pipeline(a)
        if a.execute and any(not r['health']['technical_smoke_pass'] or not all(s['valid'] for s in r['scores'].values()) for r in reports):
            p.exit(1,'Some methods failed technical smoke or scoring; inspect saved reports.\n')
    except (ValueError,RuntimeError,OSError) as exc:
        p.exit(2,f'pipeline_baselines: {exc if isinstance(exc,(ValueError,RuntimeError)) else type(exc).__name__}\n')


if __name__=='__main__':main()
