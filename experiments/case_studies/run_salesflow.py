"""§VI SalesFlow：对用户提供的隔离业务验证快照运行PROVE。
在PROVE根目录、配置PROVE_*端点后执行：
    .venv/bin/python experiments/case_studies/run_salesflow.py --tasks /path/to/tasks.jsonl --candidates /path/to/candidates.jsonl --db-root /path/to/isolated-sqlite-databases --output /path/to/new-salesflow-run
默认只打印计划；真实运行加 --execute，会发送业务题目/schema/证据到配置模型并产生费用。
输入必须为有权使用的隔离SQLite验证快照；不连接生产系统。任务不得含Gold，指标定义放context。
成功标志：输出cases.jsonl、manifest.json、usage.json；完成题数等于预期，检查逐题状态。
边界：仓库未提供SalesFlow原始业务快照与完整历史响应，不能直接独立复现论文生产效果。
本脚本不自动Gold评分，不以公开库构造示例替代真实业务证据。
"""
import argparse
from pathlib import Path
import shlex,subprocess,sys
ROOT=Path(__file__).resolve().parents[2]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tasks',type=Path,required=True,help='Gold-free tasks.jsonl with question/context; metric definitions belong in context')
    p.add_argument('--candidates',type=Path,required=True)
    p.add_argument('--db-root',type=Path,required=True,help='Independent SQLite validation snapshot only')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    cmd=[sys.executable,'-m','prove','run','--tasks',str(a.tasks.resolve()),'--candidates',str(a.candidates.resolve()),'--db-root',str(a.db_root.resolve()),'--settings',str(ROOT/'configs/repair_settings.json'),'--output',str(a.output.resolve())]
    print(shlex.join(cmd))
    if a.execute:subprocess.run(cmd,cwd=ROOT,check=True)


if __name__=='__main__':main()
