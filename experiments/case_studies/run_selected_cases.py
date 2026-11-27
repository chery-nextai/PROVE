"""§V-F / Table VI及残留错误：重新运行论文指定案例。
在PROVE根目录、准备数据和PROVE_*模型环境变量后执行：
    .venv/bin/python experiments/case_studies/run_selected_cases.py --datasets spider --output trajectories/case_studies/spider/new-run
以上只打印计划，不创建输入或调用模型；真实运行加 --execute。
风险：真实运行发送题目/schema/证据到模型，产生推理费用，只读查询数据库。
--datasets可选八个数据集；题号见export_repair_cases.py的SELECTED，保留原qid。
MySQL/PostgreSQL需对应 --connections 环境变量名映射；两种方言应分别执行，
分别提供其连接映射，不能把同一db_id的两个DSN合并进一个映射。
成功标志：每个数据集下inputs.jsonl及run/{cases.jsonl,manifest.json,usage.json}生成；
usage完成题数等于SELECTED选择数，逐题status无模型/基础设施错误。
输出目录须为新目录；当前入口不自动评分、不支持--full/--date/--resume。
边界：使用当前冻结候选及实际模型重新推理，不保证复现论文历史输出。
后续须对相同Gold评分并核对证据与论文叙述；Table VI的Spider参考为TS-SQL，BIRD为官方。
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
