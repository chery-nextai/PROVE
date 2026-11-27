# 泛化实验：修复与评分一体化

四类入口均复用 `experiments/shared/repair_pipeline.py`；按同一份修复输出独立评分，不为不同 Gold 重复调用模型。默认每组合前1题、每种组合只运行1次；`--full` 才执行全量。

| 目录／入口 | 数据集 | 模型配置 |
| --- | --- | --- |
| `datasets/pipeline.py` | spider-dk、spider-realistic、spider-syn | Qwen38-27B |
| `languages/pipeline.py` | cspider | Qwen38-27B |
| `sql_dialects/pipeline.py` | bird-mysql、bird-postgresql | Qwen38-27B |
| `model_scales/pipeline.py` | Spider、CSpider、Spider-DK、Spider-Realistic、Spider-Syn、BIRD SQLite/MySQL/PostgreSQL | Qwen3-14B、Qwen35-9B |

实际模型对应本地已有的 Qwen3.8-27B、Qwen3-14B、Qwen3.5-9B；不会将14B／9B标成Qwen3.8。`configs/models/endpoint_profiles.json` 只声明模型身份及环境变量名，不含URL或密钥。模型配置名是 `27b`、`14b`、`9b`，不是命令行目录标签。运行记录按实际 `PROVE_MODEL` 命名。

## 操作步骤

以下命令均在 PROVE 根目录执行。真实运行会把题目、schema 和数据库证据发送到已配置模型端点并产生费用；原生数据库只读访问，运行前后指纹扫描可能耗时。不得使用生产服务。

1. 安装项目及原生数据库驱动；按 `data/README.md` 准备各数据集。已有环境执行：

```bash
.venv/bin/python -m pip install -e '.[native]'
```

成功标志：导入 `prove`、`pymysql`、`psycopg` 不报错，目标数据库已准备。

2. 按 `.env.example` 配置 endpoint_profiles 所需环境变量。可在shell导出，也可创建私有配置文件并用 `--env-file /path/to/private.env` 显式读取。该文件仅接受简单 KEY=value，不执行shell命令；shell已导出同名变量优先。不要提交URL凭据、数据库密码。

成功标志：所选模型的 MODEL_NAME、MODEL_URL 可用，MODEL_NAME 与 profile 声明一致。可修改 profile JSON 的模型身份和变量映射来适配新端点，不修改算法代码。

3. SQLite 类别先查看计划，再执行冒烟：

```bash
.venv/bin/python experiments/generalization/datasets/pipeline.py --env-file /path/to/private.env
.venv/bin/python experiments/generalization/datasets/pipeline.py --env-file /path/to/private.env --execute
.venv/bin/python experiments/generalization/languages/pipeline.py --env-file /path/to/private.env --execute
.venv/bin/python experiments/generalization/model_scales/pipeline.py --datasets spider bird-sqlite --env-file /path/to/private.env --execute
```

成功标志：计划没有创建输出或模型请求；执行后各组合 `pipeline.json` 的 state=completed、technical_smoke_pass=true、valid=true。仅有 completed 不代表方法成功；模型错误的回退 SQL 也可能可评分。EX是否提高另看 report.md。

4. 原生方言需分别提供连接映射，禁止用SQLite替代。两个JSON格式均同 `configs/connections.example.json`，但应使用不同环境变量名，例如 MYSQL_* 和 PG_*，分别指向已准备好的只读 MySQL/PostgreSQL 服务。不要把DSN直接写在JSON。数据库DSN可放在上一步私有env文件中。

```bash
.venv/bin/python experiments/generalization/sql_dialects/pipeline.py \
  --env-file /path/to/private.env \
  --mysql-connections /path/to/mysql-connections.json \
  --postgresql-connections /path/to/postgresql-connections.json --execute

.venv/bin/python experiments/generalization/model_scales/pipeline.py \
  --env-file /path/to/private.env \
  --mysql-connections /path/to/mysql-connections.json \
  --postgresql-connections /path/to/postgresql-connections.json --execute
```

最后一条默认16个组合，各1题。成功标志同上；连接配置预检失败时不调用模型。运行中某个组合失败会保留记录并继续其他组合，命令最终返回非零退出码。

5. 确认冒烟通过后再全量。添加 `--full`，并选择未使用的 `--date YYYY-MM-DD`；已有目录拒绝覆盖。同一配置中断后，使用原日期和 `--resume`。默认日期为北京时间当天；同一天同一数据集／方法／模型只能保留一份配置。全量不得续跑到1题冒烟目录。

```bash
.venv/bin/python experiments/generalization/datasets/pipeline.py \
  --env-file /path/to/private.env --date YYYY-MM-DD --full --execute
```

成功标志：usage 中 completed=expected，题数与任务文件一致；各Gold评分 valid=true。运行完整不等于每题修复成功。

## 文件用途

轨迹：`trajectories/<数据集>/prove/<实际模型>/<YYYY-MM-DD>/`，包含 cases.jsonl（原始／最终SQL、trace、model_log、diagnosis）、manifest.json、usage.json。评分：`experiments/generalization/<类别>/<数据集>/prove/<实际模型>/<YYYY-MM-DD>/`，优先看 report.md 和 summary.json；pipeline.json 绑定身份和状态。Spider dev 自动评分 official/ts/chery；其他数据集评分 official/chery。

`run_cross_dataset.py` 保留为旧的修复矩阵兼容入口，未自动评分；新实验优先使用上述四类 pipeline。核心实现、CLI、评分器均复用，不迁入COVER运行时依赖，不修改COVER。
