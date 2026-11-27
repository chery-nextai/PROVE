"""PROVE 泛化实验：model_scales，修复、轨迹保存与独立Gold评估。

默认范围：Spider/CSpider/DK/Realistic/Syn、BIRD SQLite/MySQL/PostgreSQL × 14b和9b。
无需指定数据集或模型即可运行默认范围；--datasets / --models 仅用于筛选本类允许项。
27b / 14b / 9b 的实际模型分别为 Qwen38-27B / Qwen3-14B / Qwen35-9B。
端点由 configs/models/endpoint_profiles.json 映射到私有环境变量；模型名会校验。
--env-file 显式读取私有 KEY=value 文件（不执行shell），已导出同名环境变量优先。
将 /path/to/private.env 替换为实际文件；变量名与模型配置见 .env.example。

所有命令先在 PROVE 根目录执行。以下相对路径均相对于该目录。
风险：加 --execute 才真实调用模型，发送题目/schema/证据并产生费用；
不加 --execute 仅查看计划。默认每组合前1题、运行1次；--full 才全量。
--date YYYY-MM-DD 默认北京时间当天；全量须选择未占用日期，不能覆盖冒烟结果。
同配置中断续跑：原命令保留原 --date，增加 --resume。
成功标志：评分目录 pipeline.json 中 state=completed、technical_smoke_pass=true、
valid=true；report.md 查看准确率。可评分的回退结果不代表修复成功。
轨迹统一在 trajectories/<dataset>/<method>/<实际模型>/<日期>/。

默认范围冒烟（先去掉 --execute 看计划）：
    .venv/bin/python experiments/generalization/model_scales/pipeline.py --env-file /path/to/private.env --mysql-connections /path/to/mysql-connections.json --postgresql-connections /path/to/postgresql-connections.json --execute
筛选范围冒烟：
    .venv/bin/python experiments/generalization/model_scales/pipeline.py --datasets spider bird-sqlite --models 14b --env-file /path/to/private.env --mysql-connections /path/to/mysql-connections.json --postgresql-connections /path/to/postgresql-connections.json --execute
默认范围全量（YYYY-MM-DD 替换成未占用日期）：
    .venv/bin/python experiments/generalization/model_scales/pipeline.py --env-file /path/to/private.env --mysql-connections /path/to/mysql-connections.json --postgresql-connections /path/to/postgresql-connections.json --full --date YYYY-MM-DD --execute
参数说明：
    .venv/bin/python experiments/generalization/model_scales/pipeline.py --help

原生方言须安装 .[native]，连接映射JSON按 configs/connections.example.json
填写 db_id -> 环境变量名，不直接写DSN；MySQL与PostgreSQL分别提供映射。
选中哪种原生方言就提供哪种 --mysql-connections / --postgresql-connections。
DSN可在私有env文件中配置。数据库只读执行，修复前后指纹扫描可能耗时。
只选择SQLite数据集时不需要原生连接参数。
评分：experiments/generalization/model_scales/<dataset>/prove/<实际模型>/<日期>/。
Spider dev评分official/ts/chery，其他数据集评分official/chery。
完整准备步骤：experiments/generalization/README.md。
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.shared.generalization_pipeline import main

if __name__ == "__main__":
    main("model_scales")
