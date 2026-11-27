# 固定候选 SQL

本目录保存八个数据集在 **PROVE 修复之前的初始 SQL**。它们由已有 Text-to-SQL 生成器产生，整理成统一格式后冻结，用于复跑论文实验，以及在相同输入上比较不同修复方法。PROVE 运行时直接读取这些 SQL，不需要重新运行 DAIL-SQL 或 DeepEye-SQL。

候选可能存在语法或语义错误；这是修复实验的输入条件。文件不包含 gold、正确性标签或 PROVE 修复结果。

## 文件与来源

| 文件 | 数据集 / 方言 | 题数 | 来源 |
| --- | --- | ---: | --- |
| `spider.jsonl` | Spider dev / SQLite | 1,034 | DAIL-SQL 发布的 GPT-4 普通候选，原文件 `spider_dev_gpt4.txt`；没有 self-consistency |
| `cspider.jsonl` | CSpider / SQLite | 1,034 | 本地 DAIL-SQL 复现，生成模型记录为 `Qwen38-27B` |
| `spider-syn.jsonl` | Spider-Syn / SQLite | 1,034 | 本地 DAIL-SQL 复现，生成模型记录为 `Qwen38-27B` |
| `spider-realistic.jsonl` | Spider-Realistic / SQLite | 508 | 本地 DAIL-SQL 复现，生成模型记录为 `Qwen38-27B` |
| `spider-dk.jsonl` | Spider-DK / SQLite | 535 | 本地 DAIL-SQL 复现，生成模型记录为 `Qwen38-27B` |
| `bird-sqlite.jsonl` | BIRD Mini-Dev / SQLite | 500 | 本地 DeepEye-SQL 复现，生成模型记录为 `Qwen38-27B` |
| `bird-mysql.jsonl` | BIRD Mini-Dev / MySQL | 500 | DeepEye-SQL 的 MySQL 独立复现预测 `deepeye/predictions_mysql.json` |
| `bird-postgresql.jsonl` | BIRD Mini-Dev / PostgreSQL | 500 | DeepEye-SQL 的 PostgreSQL 独立复现预测 `deepeye/predictions_postgresql.json` |

MySQL 和 PostgreSQL 文件已于 2026-11-26 替换为用户指定的 DeepEye-SQL 目标方言复现预测，不再使用 SQLite 方言翻译候选。SQL 从预测 JSON 原样提取，以字符串题号映射任务 `qid`；逐题数据库和 SQL 已与配套评估文件核对，但正确性标签不进入修复输入。提供的预测文件未独立标明生成模型，不能直接沿用 SQLite 的模型名。三套 BIRD 文件各为同一批 500 题，不能混用对应数据库和 gold。

**生成模型核对事项：** BIRD SQLite 的原始 `source.json` 标注 `model: Qwen38-27B`，不是此前论文表格所写的 `Qwen3.6-27B`。此处按本地来源证据说明；这份文档不意味着论文中的模型名已修正。生成候选的模型与之后运行修复的模型是两个独立配置。

### 从哪里迁入

这些文件从原 COVER 实验中的固定候选导出，仅保留 `qid`、`db_id`、`candidate_sql`。每个数据集的 [manifest](../../data/manifests/) 记录原文件路径、原文件 SHA-256、当前规范化文件 SHA-256 和题数；原路径以 COVER 根目录为基准：

| 数据集 | manifest 中的 `candidate_source` |
| --- | --- |
| Spider | `benchmark/candidates/official/dail_sql/spider_dev_gpt4.txt` |
| CSpider | `benchmark/candidates/reproduced/dail_sql/cspider/27b/full_20261103/candidates.jsonl` |
| Spider-Syn | `benchmark/candidates/reproduced/dail_sql/spider-syn/27b/full_20261105/candidates.jsonl` |
| Spider-Realistic | `benchmark/candidates/reproduced/dail_sql/spider-realistic/27b/full_20261105/candidates.jsonl` |
| Spider-DK | `benchmark/candidates/reproduced/dail_sql/spider-dk/27b/full_20261105/candidates.jsonl` |
| BIRD SQLite | `benchmark/candidates/reproduced/deepeye_sql/candidates.jsonl` |
| BIRD MySQL | `benchmark/candidates/reproduced/deepeye_sql/deepeye/predictions_mysql.json` |
| BIRD PostgreSQL | `benchmark/candidates/reproduced/deepeye_sql/deepeye/predictions_postgresql.json` |

原 DAIL-SQL 与 BIRD SQLite 来源目录保留 `source.json`；本次提供的 MySQL/PostgreSQL `deepeye/` 目录只有预测、评估和汇总文件，未提供完整生成配置。BIRD SQLite 的详细来源记录位于 `benchmark/candidates/reproduced/deepeye_sql/sqlite/source.json`。这些历史路径用于溯源，PROVE 运行不依赖 COVER。原始文件与规范化文件的哈希不同是正常的，因为文件结构不同；具体 SQL 内容可按题号核对。

## 每行是什么

JSONL 表示每行一条 JSON 记录。例如：

```json
{"qid": 0, "db_id": "concert_singer", "candidate_sql": "SELECT count(*) FROM singer"}
```

| 字段 | 含义 |
| --- | --- |
| `qid` | 数据集内部稳定题号，与对应 `tasks.jsonl`、gold 和结果中的题号对齐；不同数据集之间不能只凭题号混合 |
| `db_id` | 执行这条 SQL 所用的数据库标识 |
| `candidate_sql` | 修复前的完整 SQL 文本 |

问题与允许使用的上下文单独存放在 `data/<dataset>/tasks.jsonl`。加载器按 `qid` 合并题目和候选，并检查题号集合、重复题号及数据库标识。gold 在评分阶段单独加载，不进入候选修复输入。

## 运行时有什么用

```text
data/<dataset>/tasks.jsonl + evaluation/candidate_sql/<dataset>.jsonl + 对应数据库
                         ↓
                  PROVE / 对比修复方法
                         ↓
             输出目录中的 cases.jsonl
          （包含 candidate_sql 和 final_sql）
                         ↓
           使用指定 gold 评分并比较修复前后
```

默认输入路径由 `configs/benchmarks/<dataset>.json` 的 `candidates` 字段指定。归档预测通常与本目录候选核对。MySQL/PostgreSQL 的旧论文结果例外：其旧翻译输入已归档到 `temp_cover/paper_results/historical_inputs/`，由 `temp_cover/paper_results/historical_inputs/candidate-inputs.json` 指定文件及 SHA-256，`temp_cover/verify_archive.py` 据此核对。旧结果不代表当前独立复现候选的修复成绩；当前新候选尚未运行 PROVE。

相关目录的分工：

| 目录 | 用途 |
| --- | --- |
| `evaluation/candidate_sql/` | 生成器提供的修复前 SQL |
| `data/` | 问题、上下文、数据库准备说明及来源 manifest |
| `evaluation/gold_sql/official_sql/`、`evaluation/gold_sql/ts_sql/` | 官方 gold、TS-SQL 独立评估参考 |
| `evaluation/gold_sql/chery_sql/` | Chery-SQL 评估参考，不能当作初始候选 |
| `outputs/`、`topline/outputs/` | 新实验的逐题结果、调用记录和评分 |
| `temp_cover/paper_results/` | 归档实验结果 |

## 如何校验与使用

以下命令在 PROVE 根目录执行，假定已按主 README 安装 `prove` 命令。

1. 先检查题目、候选和数据库是否匹配。此步骤只读本地文件，不调用模型：

   ```bash
   prove check-data --dataset spider --deep
   ```

   成功标志：返回 `ready: true`，并显示 1,034 道题、20 个数据库。`--deep` 会核对数据库 SHA-256；候选和题目哈希始终检查。其他数据集使用表中对应的文件名去掉 `.jsonl` 作为 `--dataset`。原生方言的检查通过仅说明种子文件准备好，服务准备另见 `docs/native-databases.md`。

2. 配置模型端点与凭据、准备好数据库后运行。此步骤会把题目、schema 和证据发送到配置的模型端点，消耗调用额度，并写入指定的新输出目录：

   ```bash
   prove run --dataset spider --settings configs/repair_settings.json --output outputs/spider-new-run
   ```

   成功标志：命令报告 `completed: 1034`；输出目录的 `usage.json` 中 `completed` 等于 `expected`，且 `stopped: false`。完整覆盖不代表每题修复成功，仍需检查逐题状态与独立评分。

### 换候选与 SC 实验

自定义候选应采用上面的 JSONL 格式，与该数据集题号、数据库逐题对齐，并保存为独立文件；通过 `prove run --candidates <文件>` 显式指定。不要直接覆盖这里的冻结输入，否则 manifest 和归档结果的一致性检查会失败，也会改变后续默认实验的输入。

2026-11-26 的 Spider GPT-4 self-consistency 实验使用独立文件 `outputs/spider-dail-sc-20261126/sc.candidates.jsonl`，对应原始 `spider_dev_gpt4_sc.txt`。本目录的 `spider.jsonl` 仍是普通版本。该次结果见实验目录中的 `RESULTS.md`；默认输入没有因这次实验而改变。

## 其他文件与许可

- `licenses/dail-sql-LICENSE.txt`、`licenses/deepeye-sql-LICENSE`：保留的上游许可文本；具体再分发说明见 [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md)。项目代码许可证不自动替代第三方材料许可。
- `.DS_Store`：macOS 自动生成的目录显示缓存，运行程序不读取它，与实验内容无关。

核对日期：2026-11-26。八份当前候选的题数及规范化 SHA-256 均与 manifest 一致，八份原始来源文件的 SHA-256 也与 manifest 一致。
