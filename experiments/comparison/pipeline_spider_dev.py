"""PROVE 主方法：spider 修复与评估一体化入口。

用途：只运行 PROVE；数据集固定为 spider，无需也不接受 --datasets。
模型：从已导出的 PROVE_MODEL、PROVE_BASE_URL、PROVE_API_KEY 读取实际端点；
没有 --models 或 --env-file 参数，不自动固定为27B。设置方法见 .env.example。
候选先经 PROVE 修复，再对同一结果评分 official / ts / chery，不会为不同Gold重复修复。
区别：另一主方法入口只切换数据集；pipeline_baselines.py 则运行四种对照方法。

所有命令先在 PROVE 根目录执行。以下相对路径均相对于该目录。
风险：加 --execute 才真实调用模型，发送题目/schema/证据并产生费用；
不加 --execute 仅查看计划。默认每组合前1题、运行1次；--full 才全量。
--date YYYY-MM-DD 默认北京时间当天；全量须选择未占用日期，不能覆盖冒烟结果。
同配置中断续跑：原命令保留原 --date，增加 --resume。
成功标志：评分目录 pipeline.json 中 state=completed、technical_smoke_pass=true、
valid=true；report.md 查看准确率。可评分的回退结果不代表修复成功。
轨迹统一在 trajectories/<dataset>/<method>/<实际模型>/<日期>/。

冒烟（先配置并导出 PROVE_*；去掉 --execute 可看计划）：
    .venv/bin/python experiments/comparison/pipeline_spider_dev.py --limit 1 --execute
全量（YYYY-MM-DD 替换成未占用日期）：
    .venv/bin/python experiments/comparison/pipeline_spider_dev.py --full --date YYYY-MM-DD --execute
参数说明：
    .venv/bin/python experiments/comparison/pipeline_spider_dev.py --help
评分：experiments/comparison/spider/prove/<实际模型>/<日期>/。
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.shared.repair_pipeline import parser, run_pipeline, main

if __name__ == '__main__':
    main(dataset='spider')
