# 方法比较脚本与评分结果

本目录保留 Spider dev、BIRD SQLite 的 PROVE 与对照方法评分，以及 Gold 标签变化分析脚本 `analyze_gold_changes.py`。泛化实验评分按类别存放在 `experiments/generalization/{datasets,languages,sql_dialects,model_scales}/`，不放在这里。生成结果默认不纳入 Git 或源码分发包。

```text
comparison/<dataset>/<method>/<实际模型>/<日期>/
├── official/            # 官方 Gold 的独立评分
├── ts/                  # TS-SQL：仅 Spider pipeline
├── chery/               # Chery-SQL 的独立评分
├── pipeline.json        # 配置、输入哈希、两侧路径、阶段状态
├── summary.json         # 同一次修复的多套 Gold 汇总
└── report.md            # 优先阅读的结果表
```

每个 Gold 子目录包含 `evaluation.jsonl`、`summary.json`、`report.md` 和 `manifest.json`。逐题结果回答“哪些题改对或改错”；汇总回答“准确率、修复数、退化数、不可评分数”；manifest 绑定实际输入、数据库与评分器版本，防止混用不同运行。

原始 SQL、完整修复轨迹和模型日志在 `trajectories/<dataset>/<method>/<实际模型>/<日期>/cases.jsonl`，无需在评分目录再复制一份。运行中间文件与锁由程序管理。

运行示例（先配置实际模型服务）：

```bash
python experiments/comparison/pipeline_spider_dev.py --limit 1 --date 2026-11-26 --execute
python experiments/comparison/pipeline_bird_sqlite.py --limit 1 --date 2026-11-26 --execute
```

成功标志：对应评分目录的 `pipeline.json` 为 `completed`、`technical_smoke_pass` 为 true，各 Gold 的 `valid` 为 true，并覆盖预期题数。模型响应错误仍可能产生可评分的回退 SQL，故还要检查轨迹的 status 和 model_log，不能只看 EX。一次冒烟的100%不是全数据集准确率。

## 对照方法

`pipeline_baselines.py` 把 MapleDoctor、PV-SQL、Self-Refine、EFR 的运行和评分连起来。方法目录名为 `maple`、`pv_sql`、`self_refine`、`efr`，层级统一为数据集/方法/模型/日期。优先看各方法 `report.md` 与 `summary.json`；`predictions.jsonl` 用于独立重评分。详细记录及 `health.json` 保存于对应 `trajectories/<dataset>/<method>/<实际模型>/<日期>/`，用于排查模型、预算或基础设施问题；过程字段遵循各方法的实现。

## 执行入口

- `pipeline_spider_dev.py`：PROVE 修复 Spider dev，自动对官方／TS-SQL／Chery-SQL 评分。
- `pipeline_bird_sqlite.py`：PROVE 修复 BIRD SQLite，自动对官方／Chery-SQL 评分。
- `pipeline_baselines.py`：MapleDoctor、PV-SQL、Self-Refine、EFR 的修复与评分，可筛选方法和数据集。

具体冒烟、全量与续跑命令均写在各脚本文件开头。三个入口已从 experiments 根目录迁入本目录，旧路径不再保留。
