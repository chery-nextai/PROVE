"""Run from the PROVE repository root: python -m topline --help."""
import argparse
import json
from pathlib import Path
from topline.protocol import DATASETS,METHODS


def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest='command',required=True)
    prepare=commands.add_parser('prepare')
    prepare.add_argument('--root',type=Path,default=Path.cwd())
    prepare.add_argument('--protocol',choices=('smoke','full'),default='smoke')
    prepare.add_argument('--output',type=Path,required=True)
    run=commands.add_parser('run')
    run.add_argument('--root',type=Path,default=Path.cwd())
    run.add_argument('--dataset',choices=DATASETS,required=True)
    run.add_argument('--method',choices=METHODS,required=True)
    run.add_argument('--tasks',type=Path,required=True)
    run.add_argument('--output',type=Path,required=True)
    run.add_argument('--settings',type=Path)
    run.add_argument('--options',type=Path,help='Method-specific public options; never credentials')
    run.add_argument('--resume',action='store_true')
    score=commands.add_parser('evaluate')
    score.add_argument('--root',type=Path,default=Path.cwd())
    score.add_argument('--dataset',choices=DATASETS,required=True)
    score.add_argument('--cases',type=Path,required=True)
    score.add_argument('--gold',choices=('official','ts','chery'),default='official')
    score.add_argument('--output',type=Path,required=True)
    score.add_argument('--workers',type=int,default=2)
    suite=commands.add_parser('suite',help='Execute all requested methods, repeats and independent scoring')
    suite.add_argument('--root',type=Path,default=Path.cwd())
    suite.add_argument('--protocol',choices=('smoke','full'),default='smoke')
    suite.add_argument('--methods',nargs='+',choices=METHODS)
    suite.add_argument('--settings',type=Path)
    suite.add_argument('--options',type=Path,help='JSON object keyed by method, public resource/configuration options only')
    suite.add_argument('--output',type=Path,required=True)
    suite.add_argument('--resume',action='store_true')
    args=p.parse_args()
    if args.command=='suite':
        from topline.suite import execute
        result=execute(args.root,args.output,protocol=args.protocol,methods=args.methods,settings=args.settings,
            options=json.loads(args.options.read_text()) if args.options else None,resume=args.resume)
    elif args.command=='prepare':
        from topline.protocol import prepare
        result=prepare(args.root,args.output,args.protocol)
    elif args.command=='run':
        from topline.runtime import run
        result=run(args.root,args.dataset,args.method,args.tasks,args.output,args.settings,
            json.loads(args.options.read_text()) if args.options else None,args.resume)
    else:
        from prove.data import benchmark
        from prove.evaluation.runner import evaluate
        config=benchmark(args.root,args.dataset)
        if args.gold=='ts' and args.dataset!='spider':
            p.error('TS gold is Spider-only')
        gold=args.root/'evaluation/gold_sql/ts_sql/spider.jsonl' if args.gold=='ts' else config['gold']
        if args.gold=='chery':
            gold=args.root/'evaluation/gold_sql/chery_sql'/f'{args.dataset}.jsonl'
        result=evaluate(args.cases,gold,args.output,family=config['family'],db_root=config['db_root'],workers=args.workers)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.command=='suite' and not result['all_technical_smoke_pass']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
