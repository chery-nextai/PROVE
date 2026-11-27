# 评分参考与数据组织

本目录集中保存修复前的候选 SQL 和独立评分所用的 gold SQL。`candidate_sql/` 同时用于修复输入和候选基线评估；`gold_sql/` 只用于评分，不进入 PROVE 的在线修复输入。运行轨迹在 `trajectories/` 或指定输出目录。

```text
evaluation/
├── candidate_sql/   # 八个数据集的固定初始候选 SQL
└── gold_sql/
    ├── official_sql/ # 八个数据集的官方 SQL 规范化导出
    ├── ts_sql/       # 五个 Spider 系列数据集的 TS-SQL 修正版导出
    └── chery_sql/    # 八个数据集的 Chery-SQL 最新决策导出及来源 manifest
```

各子目录使用统一数据集文件名，例如 `spider.jsonl`、`bird-sqlite.jsonl`。候选来源见 [candidate_sql/README.md](candidate_sql/README.md)。官方记录是原始数据集的规范化表示，来源和 SHA-256 见 `data/manifests/`；Chery-SQL 的导出规则和未裁决项见 [其 README](gold_sql/chery_sql/README.md)。不同参考答案不应混报为相同评分口径。

## 对同一份预测分别评分

在 PROVE 根目录执行，先准备匹配的本地数据库。以下命令只执行 SQL，不调用模型，但会消耗本地查询时间并写入新的评分目录：

```bash
prove evaluate --cases /path/to/cases.jsonl \
  --gold evaluation/gold_sql/official_sql/spider.jsonl \
  --db-root data/spider/database --workers 8 --output outputs/score-official-new

prove evaluate --cases /path/to/cases.jsonl \
  --gold evaluation/gold_sql/ts_sql/spider.jsonl \
  --db-root data/spider/database --workers 8 --output outputs/score-ts-new

prove evaluate --cases /path/to/cases.jsonl \
  --gold evaluation/gold_sql/chery_sql/spider.jsonl \
  --db-root data/spider/database --workers 8 --output outputs/score-chery-new
```

将 cases 路径替换为实际预测文件。成功标志：产出 `summary.json`、`evaluation.jsonl` 和 `report.md`；完整有效评分需 `valid: true`、未判定数为 0，且覆盖预期题数。

BIRD SQLite 使用 `--family bird`、对应 `bird-sqlite.jsonl` 和 `data/bird-sqlite/database`；原生 MySQL/PostgreSQL 还需显式 `--dialect` 与 `--connections`，详见 `docs/native-databases.md`。Topline 的 `--gold official|ts|chery` 选择方式不变。

## 2026-11-26 路径迁移

本次仅移动候选和 gold 文件、调整目录名称，没有重新生成 SQL 或重新裁决参考答案。8 份候选 JSONL、21 份 gold JSONL 和 8 份 Chery-SQL 来源 manifest 的字节保持不变。当前配置、入口、文档与测试使用新路径；历史运行 manifest、配置快照、来源记录及归档评分中的旧路径原样保留，不能据此认定历史结果已重新评分。重跑历史命令时需使用新路径和新的输出目录。
