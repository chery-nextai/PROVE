"""消融实验：修复、轨迹保存、多Gold评分一体化。

在PROVE根目录执行；先配置并导出 PROVE_MODEL / PROVE_BASE_URL / PROVE_API_KEY。
模型使用实际环境配置，不接受只用于命名的 --model-tag，不自动固定27B。
默认：Spider dev、BIRD SQLite × prove、without_task_grounding、
without_adaptive_probes、efr，各前1题、1次，共8组合。
--datasets / --methods 可筛选；--full 才全量，--limit N 指定前N题。

查看计划（不调用模型、不写结果）：
    .venv/bin/python experiments/ablation/pipeline.py
冒烟（产生推理费用，向配置端点发送题目/schema/证据）：
    .venv/bin/python experiments/ablation/pipeline.py --execute
只测Spider的两个变体：
    .venv/bin/python experiments/ablation/pipeline.py --datasets spider --methods without_task_grounding without_adaptive_probes --execute
全量（日期替换为未使用的日期，避免与冒烟冲突）：
    .venv/bin/python experiments/ablation/pipeline.py --full --date YYYY-MM-DD --execute
续跑：相同命令保留原 --date，增加 --resume；禁止变更配置覆盖旧结果。
参数说明：
    .venv/bin/python experiments/ablation/pipeline.py --help

轨迹：trajectories/<dataset>/<method>/<实际模型>/<日期>/。
评分：experiments/ablation/<dataset>/<method>/<实际模型>/<日期>/。
Spider评分official/ts/chery；BIRD评分official/chery。
成功标志：pipeline.json中state=completed、technical_smoke_pass=true、valid=true。
report.md查看准确率，cases.jsonl查看过程；模型失败的回退SQL可评分不算技术通过。
算法来自COVER消融实现的迁移，直接复用PROVE内部策略，不依赖或修改COVER。
同一天同数据集/方法/模型的轨迹已存在时拒绝覆盖；不同实验也不能覆盖该轨迹。
配对分析仍用 analyze_paired.py，输入同数据集同Gold的两份evaluation.jsonl。
"""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.shared.repair_pipeline import parser as repair_parser, run_pipeline

ROOT = Path(__file__).resolve().parents[2]
METHODS = ('prove', 'without_task_grounding', 'without_adaptive_probes', 'efr')


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--datasets', nargs='+', choices=('spider', 'bird-sqlite'), default=['spider', 'bird-sqlite'])
    p.add_argument('--methods', nargs='+', choices=METHODS, default=list(METHODS))
    p.add_argument('--date')
    scope = p.add_mutually_exclusive_group()
    scope.add_argument('--limit', type=int)
    scope.add_argument('--full', action='store_true')
    p.add_argument('--settings', type=Path, default=Path('configs/repair_settings.json'))
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--resume', action='store_true')
    p.add_argument('--execute', action='store_true')
    return p


def pipeline(args):
    if len(set(args.datasets)) != len(args.datasets) or len(set(args.methods)) != len(args.methods):
        raise ValueError('Duplicate datasets or methods')
    results = []
    for dataset in args.datasets:
        for method in args.methods:
            command = ['--root', str(args.root), '--settings', str(args.settings), '--workers', str(args.workers)]
            if args.date:
                command += ['--date', args.date]
            if args.full:
                command += ['--full']
            elif args.limit is not None:
                command += ['--limit', str(args.limit)]
            if args.resume:
                command += ['--resume']
            if args.execute:
                command += ['--execute']
            cell = repair_parser(dataset).parse_args(command)
            cell.method = method
            cell.score_root = args.root.resolve()/'experiments/ablation'
            try:
                report = run_pipeline(cell)
                results.append(dict(dataset=dataset, method=method, report=report,
                    success=report is None or (report['health']['technical_smoke_pass'] and all(s['valid'] for s in report['scores'].values()))))
            except Exception as exc:
                results.append(dict(dataset=dataset, method=method, success=False, error_type=type(exc).__name__))
                print(f'{dataset}/{method}: failed ({type(exc).__name__}); inspect retained run files.', flush=True)
    return results


def main(argv=None):
    p = parser()
    try:
        results = pipeline(p.parse_args(argv))
    except ValueError as exc:
        p.exit(2, str(exc)+'\n')
    if any(not r['success'] for r in results):
        p.exit(1, 'Some ablation cells failed; inspect saved reports.\n')


if __name__ == '__main__':
    main()
