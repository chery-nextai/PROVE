# PROVE 论文实验复现

本目录按 PROVE 论文实验分类整理执行入口（本地论文工作稿不随仓库发布），迁移依据是 COVER 的实际实现、配置和题号选择。推荐使用各分类的 `pipeline*.py`：默认少量题冒烟，显式 `--full` 运行相应完整范围。`experiments/run.py` 与 `python -m topline suite` 是高级矩阵工具，不是额外必跑步骤。核心修复与评分算法分别复用 `src/prove/`、`src/prove/evaluation/`；不复制评分算法。各类实验通过对应 pipeline 串联修复与评分；内部共享实现避免重复修复或评分逻辑。共享模块分组、调用关系及论文关联见 [shared说明](shared/README.md)。

COVER 全程只读；来源哈希见 [迁移来源](../docs/provenance/experiment-cover-sources-20261126.json)。运行不依赖 COVER。历史结果暂存 `temp_cover/`，数据集 pipeline 将轨迹写入 `trajectories/<dataset>/<method>/<实际模型>/<日期>/`，主结果及对照评分写入 `experiments/comparison/<dataset>/<method>/<实际模型>/<日期>/`，泛化评分写入 `experiments/generalization/<类别>/<dataset>/<method>/<实际模型>/<日期>/`；其他实验仍遵循各自的 `--output`。生成结果默认不纳入Git和发布包。

| 论文实验 | 执行入口 | 结果处理 |
| --- | --- | --- |
| §V-B / 表IV：PROVE 主结果 | `comparison/pipeline_spider_dev.py`、`comparison/pipeline_bird_sqlite.py` | pipeline 内自动完成 |
| 表IV：MapleDoctor、PV-SQL、Self-Refine | `comparison/pipeline_baselines.py` | `shared/score_matrix.py` |
| §V-B / 图4：Gold 标签变化 | 同一预测先评分 | `comparison/analyze_gold_changes.py` |
| §V-C / 图5：八数据集、三模型 | `generalization/{datasets,languages,sql_dialects,model_scales}/pipeline.py` | pipeline 内自动完成 |
| §V-D / 表V：Full、无Grounding、无按需探针、EFR | `ablation/pipeline.py` | pipeline 内自动评分；`ablation/analyze_paired.py` 做配对分析 |
| §V-E：calls / tokens / latency | `efficiency/pipeline_resources.py` | pipeline 内统计；实现为 `shared/report_resources.py` |
| §V-E / 图6：三类预算曲线 | `efficiency/pipeline_budget.py` | pipeline 内评分与绘图；绘图实现为 `shared/plot_sweeps.py` |
| §V-E / 图7：四组参数交互 | `efficiency/pipeline_interactions.py` | pipeline 内评分与绘图 |
| 图1：真实 qid885 | `case_studies/replay_intro.py` | 真实响应回放；不是新模型推理 |
| §V-F / 表VI及残留错误 | `case_studies/run_selected_cases.py` | `case_studies/export_repair_cases.py`，评分及人工核对叙述 |
| §VI：SalesFlow | `case_studies/run_salesflow.py` | 需要独立验证数据；公开库构造例另见 `case_studies/reproduce_public_error_patterns.py` |
| §IV：Chery-SQL 导出 | `../scripts/export_chery.py` | 需要真实人审工作簿；不自动替代人工裁决 |

## 运行与评分

先安装仓库并准备匹配数据库，按 [数据说明](../data/README.md) 和 [快速开始](../docs/quickstart.zh-CN.md) 配置。所有命令在 PROVE 根目录运行；每个脚本的 `--help` 列出参数。

运行入口默认展示计划，不调用模型；加 `--execute` 后才向 `PROVE_BASE_URL` 对应模型发送题目、schema 和数据库证据，产生推理费用。`--model-tag` 仅命名目录，不能切换模型。

```bash
python experiments/comparison/pipeline_spider_dev.py --limit 1 --date 2026-11-26 --execute
python experiments/comparison/pipeline_bird_sqlite.py --limit 1 --date 2026-11-26 --execute
python experiments/ablation/pipeline.py --limit 1 --execute
python experiments/generalization/run_cross_dataset.py --model-tag 9b \
  --datasets spider cspider spider-syn spider-dk spider-realistic bird-sqlite \
  --output outputs/generalization
python experiments/efficiency/pipeline_resources.py --execute
```

成功标志：打印预期的数据集、方法及独立输出目录。先加 `--limit 1 --execute` 在**新的冒烟目录**试运行；成功时输出 `manifest.json`、`cases.jsonl`、`usage.json`。pipeline 全量须改为 `--full` 并使用新的日期目录；其他矩阵入口全量时去掉 limit。原生方言必须提供 `--connections` 并准备真实服务。

两个 pipeline 默认仅1题冒烟；全量须显式 `--full`，每次只运行一次。pipeline 的轨迹目录含 `cases.jsonl`、`manifest.json`、`usage.json`；评分目录含各 Gold 子目录及 `summary.json`、`report.md`、`pipeline.json`。`--date` 默认是北京时间当天日期（YYYY-MM-DD）；模型目录来自实际 `PROVE_MODEL`，不另起标签。失败保留检查点，指定原 `--date` 的相同命令加 `--resume` 续跑；已完成评分会核对输入哈希后复用。

其他矩阵实验默认重复 **1 次**，遵循用户指示；论文表V与资源分析使用三次，若要重做相同统计须显式 `--repeats 3`。不把一次运行报告为均值±标准差。

```bash
python experiments/shared/score_matrix.py --input outputs/main --output outputs/main-scores
python experiments/shared/scoring.py --dataset spider --cases /path/to/cases.jsonl \
  --gold official ts chery --output outputs/one-run-scores
```

评分计划也需加 `--execute` 才查询数据库和写结果，不调用模型。成功标志：每个 gold 目录有 `summary.json`、`evaluation.jsonl`、`report.md`；同时检查总题数、不可评分数和 `valid`。汇总脚本 `shared/summarize.py` 收集各 run，`shared/repeat_statistics.py` 对显式选定的同配置重复计算均值和样本标准差。

## 预算与参数交互

`configs/experiments/exploratory_qids.json` 保留 COVER 原始60题/数据集，共120题，不用前60题代替。10组预算为1200实例、最多7680模型请求；49组参数为5880实例、最多47880模型请求。配置与提交顺序已和 COVER 原函数逐项核对。

```bash
python experiments/efficiency/pipeline_budget.py
python experiments/efficiency/pipeline_interactions.py
```

默认仅每数据集1个矩阵实例；显式 `--full` 才运行上述完整探索矩阵。pipeline自动评分并在完整有效时绘图，冒烟不绘论文曲线。详细命令、布局、资源统计与复现边界见 [效率实验说明](efficiency/README.md)。

## 复现边界与尚缺材料

- 脚本已接通不等于全量新推理已复现历史数字。本轮未运行付费全量实验；参数扫描迁移还未与 COVER 做49配置全量请求/结果差分，当前验证包括默认真实回放、非默认contract隔离和离线冒烟。
- 当前 MySQL/PostgreSQL 候选已按用户要求替换为目标方言独立复现预测；旧论文归档绑定的是此前翻译候选。使用当前输入只能产生新版本结果，不能期待逐字复现旧分数。
- 论文声称200行 probe cap，而现有实现执行上限为20000、默认展示5行；本次不暗改配置来消除这个已知差异。
- 完整历史轨迹和 orphan/inflight 请求账本未全量迁入；资源脚本明确只统计最终任务日志，不冒充完整请求账本。耗时还受模型服务和机器负载影响。
- SalesFlow 的原始业务数据和实际修复响应未提供公开快照，不能独立重放生产案例。`run_salesflow.py` 需要调用者准备隔离的SQLite验证快照；公开数据库构造例只验证错误模式，不证明PROVE生产效果。
- 第三方固定提示词外部报告值没有预测文件，不能伪造为本仓库复跑；Chery人审也不能以脚本自动生成替代。

完整历史审查范围见 [论文任务检查方案](../docs/temp/PROVE_论文任务复现审查与验证方案_20261125.md)，其中旧题号、表号和路径以本文件及当前论文为准。

## 对照方法的一体化 pipeline

```bash
# 四种方法 × Spider/BIRD SQLite，各1题，运行后自动评分
# Maple 使用已准备的独立依赖环境；其他方法也可用普通 .venv
topline/.cache/maple-venv/bin/python experiments/comparison/pipeline_baselines.py --limit 1 --execute

# 只测试一种方法、一个数据集
python experiments/comparison/pipeline_baselines.py --datasets spider --methods efr --limit 1 --execute
```

默认方法为 `maple pv_sql self_refine efr`，数据集为 `spider bird-sqlite`；`--full` 才跑全量，默认仅1题。实际模型仍由 `PROVE_MODEL` 配置。Maple 资源配置为 `configs/experiments/baseline_resources.json`，必须先按 topline 文档准备真实检索缓存，不自动下载或替代为模拟检索。

结果在 `experiments/comparison/<数据集>/<方法>/<实际模型>/<YYYY-MM-DD>/`：`predictions.jsonl` 仅存初始/最终 SQL 和状态；各 Gold 子目录是评分，根目录 `report.md` / `summary.json` 是汇总。详细运行记录保存到 `trajectories/<数据集>/<方法>/<实际模型>/<YYYY-MM-DD>/`，包括 `cases.jsonl`、`manifest.json`、`usage.json`、`health.json`；Maple 还保留资源准备记录。各方法记录自身实际产生的 trace、model_log、诊断字段，不人为补成 PROVE 四阶段。规则直接完成的题目可能没有模型调用。技术检查与 EX 评分分别报告，不能把可评分的失败回退当作方法成功。

同一日期相同配置加 `--date YYYY-MM-DD --resume` 续跑；不同配置不得覆盖已有目录。Spider评估official/ts/chery，BIRD评估official/chery。各方法是论文中的固定候选预算适配版本，不是恢复原作者榜单分数。

泛化实验四类一体化入口、端点选择和原生连接步骤见 [泛化实验说明](generalization/README.md)。

实验前的数据完整性与Gold对齐检查统一使用 `scripts/check_benchmarks.py`，不在 experiments 下另设 data 目录。
