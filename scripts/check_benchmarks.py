"""检查八个数据集的冻结输入、数据库文件与Gold对齐情况。

在PROVE根目录执行；只读本地文件，不调用模型或数据库服务，不修改数据：
    .venv/bin/python scripts/check_benchmarks.py
只检查指定数据集：
    .venv/bin/python scripts/check_benchmarks.py --datasets spider bird-sqlite
深度检查数据库文件SHA-256（读取大文件，耗时较长）：
    .venv/bin/python scripts/check_benchmarks.py --deep
成功标志：所有报告ready=true、problems为空，进程退出码为0。
--root可指定独立PROVE根目录。默认检查全部八个数据集。
MySQL/PostgreSQL仅检查本地种子文件，不验证实际服务、已导入数据或只读权限。
此工具检查数据准备与对齐，不执行修复、不计算准确率。
"""
import argparse,json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prove.data import benchmark,check_data,read_rows
from experiments.run import DATASETS


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--datasets',nargs='+',choices=DATASETS,default=list(DATASETS))
    p.add_argument('--deep',action='store_true')
    a=p.parse_args();reports=[]
    for ds in a.datasets:
        cfg=benchmark(a.root,ds);report=check_data(cfg,deep=a.deep)
        tasks={r['qid']:r for r in read_rows(cfg['tasks'])}
        for family in ('official_sql','ts_sql','chery_sql'):
            path=a.root/'evaluation/gold_sql'/family/f'{ds}.jsonl'
            if not path.exists():continue
            rows=read_rows(path)
            if len(rows)!=len(tasks) or {r['qid'] for r in rows}!=set(tasks):raise ValueError('Gold qid mismatch: '+str(path))
            if any(r['db_id']!=tasks[r['qid']]['db_id'] or r['question']!=tasks[r['qid']]['question'] for r in rows):raise ValueError('Gold/task mismatch: '+str(path))
        reports.append(report)
    print(json.dumps(reports,indent=2))
    if not all(r['ready'] for r in reports):raise SystemExit(1)


if __name__=='__main__':main()
