# 方法运行轨迹

本目录保存用于阅读、审计和离线回放的 PROVE 及对照方法真实运行轨迹。原目录名为 `examples/`；改名是为了明确这里存放的是运行证据，不只是演示示例。轨迹不放在 `experiments/` 或 `evaluation/gold_sql/chery_sql/` 中。

## 轨迹由哪些代码产生

| 文件 | 职责 |
| --- | --- |
| `src/prove/pipeline.py` | 按执行顺序追加 `trace`：题意约束、提案动作、探针观测、审查意见、审查更新、接受后的 checkpoint、结束或失败事件；最后返回完整逐题记录 |
| `src/prove/evidence.py` | `observe()` 执行探针并记录探针 SQL、检查目标、谓词观测及执行摘要 |
| `src/prove/stages.py` | 调用模型提案／审查并判断审查结果；相关结果由 pipeline 写入轨迹 |
| `src/prove/models.py` | `Client.ask()` 保存 `model_log`，包括请求提示、响应、调用状态及用量；不是仅保存最终 SQL |
| `src/prove/records.py` | 定义诊断、检查和数据库执行记录的数据结构 |
| `src/prove/runtime/runner.py` | 每完成一题原子保存 `progress/<qid>.json`；结束时汇总为 `cases.jsonl`，保存 manifest 和用量；汇总后清理已合并的 progress 文件 |
| `src/prove/replay.py`、`scripts/replay_case.py` | 将已记录响应用于离线回放；回放会执行本地 SQL，不发送模型网络请求 |

`trace` 是结构化事件顺序，`model_log` 是模型交互记录，`diagnosis` 包含诊断与数据库执行证据。三者共同说明过程。日志反映程序实际记录的请求、响应和决策，不应被描述为模型内部不可见的推理过程。探针结果可能受行数和证据大小上限约束，记录不保证包含完整查询结果。

## 现有资料与完整性边界

- `spider_885/`：论文选定的真实单题回放资料，包括输入 `item.json`、记录响应 `responses.json`、预期结果 `expected.json` 和来源 `source.json`。这是回放包，不是全量逐轮日志集。该真实轨迹没有 join-only 中间提案；构造的 join-only 拒绝循环演示在 `prove demo` 中，不能冒充该题的历史。
- 原论文各数据集的完整历史运行日志尚未全量迁入。`temp_cover/paper_results/predictions/<dataset>/*.predictions.jsonl` 是紧凑预测，只有修复前后 SQL 和状态，不能由此还原中间提案／探针／审查。
- 新运行会在显式指定的输出目录保存轨迹。例如本地 `outputs/spider-dail-sc-20261126/run/cases.jsonl` 已包含 1,034 题的 `trace`、`model_log`、`diagnosis` 和执行摘要。该 SC 实验不是原论文普通候选的运行轨迹。

Spider/BIRD SQLite pipeline 自动将新轨迹保存到本目录；其他实验按各自的显式输出路径保存，不自动搬迁既有历史。以后将选定真实运行的轨迹归档到这里时，应按数据集与运行标识组织，并保留来源文件 SHA-256、代码／配置身份、题号和覆盖范围。缺失事件应明确标记，不能用重跑或构造演示填补历史。

## 回放 qid 885

在 PROVE 根目录、已安装项目且准备好 Spider 数据库后执行。此操作只读本地数据库，不消耗模型额度：

```bash
python scripts/replay_case.py --case trajectories/spider_885
```

成功标志：`matched: true`、`network_requests: 0`，回放 4 次模型响应、执行 3 次修复数据库查询。路径参数可省略，默认就是该案例。

## 生成 Spider / BIRD 全量运行轨迹

轨迹在真实修复过程中同步产生，无需独立的“生成轨迹”模型调用。先按主 README 配置模型端点并准备对应数据库；以下命令会发送题目、schema 和证据到该端点，消耗模型调用额度，并在指定的新目录写入结果。

在 PROVE 根目录执行：

```bash
prove run --dataset spider --trace-mode full --output trajectories/spider/prove/your-model/2026-11-26
prove run --dataset bird-sqlite --trace-mode full --output trajectories/bird-sqlite/prove/your-model/2026-11-26
```

`your-model` 请替换为实际模型名；直接使用 `prove run` 时目录由调用者指定，推荐优先使用文末 pipeline 自动生成模型和日期目录。每条命令各自启动一次全量修复；不要为获取同一运行的轨迹再重复跑一次。成功标志：`usage.json` 中 `completed == expected`、`stopped: false`，Spider 为 1,034 题，BIRD SQLite 为 500 题；`cases.jsonl` 每题包含 `trace`、`model_log`、`diagnosis`。失败题也保留，完整覆盖不等于全部修复成功。

Spider 系列将 `--dataset` 替换为 `cspider`、`spider-syn`、`spider-realistic` 或 `spider-dk` 即可。BIRD 原生服务准备好后执行：

```bash
prove run --dataset bird-mysql --connections /path/to/connections.json \
  --trace-mode full --output trajectories/bird-mysql/prove/your-model/2026-11-26
prove run --dataset bird-postgresql --connections /path/to/connections.json \
  --trace-mode full --output trajectories/bird-postgresql/prove/your-model/2026-11-26
```

`connections.json` 映射数据库标识到连接环境变量名，具体见 `docs/native-databases.md`。成功标志同上，每种 BIRD 方言各 500 题；该连接文件路径需要替换为实际路径。

### 记录开关

| 设置 | 保存内容 |
| --- | --- |
| `--trace-mode full`（默认） | 完整保留代码产生的结构化轨迹、诊断和模型交互记录 |
| `--trace-mode off` | 结果中省略 `trace`、`model_log`、`diagnosis`；保留候选／最终 SQL、状态、执行摘要和调用计数，仍可评分 |

这控制的是**保存／返回详细轨迹**，不关闭修复过程内部的证据收集或记录，不减少推理费用，也不是内存优化。`off` 模式不会把详细轨迹写入逐题检查点或最终结果文件，之后无法仅凭文件恢复历史细节。初始和最终执行摘要仍保留，因此 `off` 不是数据库证据的完全脱敏模式。

也可在 settings JSON 中写 `"trace_mode": "full"` 或 `"off"`；CLI 显式参数优先。Python 入口 `repair_sql(..., settings=Settings(trace_mode='off'))` 使用同一输出规则；底层 `prove.pipeline.repair()` 始终返回完整内部记录，供控制和回放使用。Topline 批量运行可通过其 settings 文件设置该字段。

模式会写入运行 manifest；断点续跑必须保持模式和其余运行身份不变。更改模式应使用新输出目录，不会自动修改历史文件。大型全量轨迹归档发布时提供独立下载，不应把所有本地运行日志加入源码发行包。

## 读取新运行中的单题轨迹

`cases.jsonl` 每行对应一题，以 `qid` 定位；重点阅读 `candidate_sql` → `trace` → `final_sql`，并结合 `model_log`、`diagnosis` 和最终状态。`abstained`、预算耗尽或失败也应保留，不能仅归档成功修复。

Chery-SQL 是独立的评估参考，不是轨迹生成器。更换 Chery-SQL 后可重新评分同一份预测，无需改写原运行轨迹。

## 数据集 pipeline 的自动存储

`pipeline_spider_dev.py`、`pipeline_bird_sqlite.py`（方法名 `prove`）及 `pipeline_baselines.py`（方法名 `maple`、`pv_sql`、`self_refine`、`efr`）自动使用：

```text
trajectories/<dataset>/<method>/<PROVE_MODEL>/<日期>/
├── cases.jsonl   # 每题的初始/最终SQL、状态、完整轨迹与模型日志
├── manifest.json # 模型、配置、实现和输入/数据库指纹；用于一致续跑
├── usage.json    # 完成题数、调用次数、token及批次耗时
└── progress/     # 运行中的逐题检查点；汇总后通常为空
```

`--date` 可指定日期，默认北京时间当天日期（YYYY-MM-DD）；实际模型名中的目录分隔符会安全替换。同一天同一方法只保存一个运行；已有结果拒绝覆盖，续跑须显式使用 `--resume`。`--trace-mode off` 时 cases 仍包含 SQL 和评分所需字段，但不保留详细 trace、model_log、diagnosis。Gold 判定不进入在线修复阶段。

三套/两套 Gold 的评分另存 `experiments/comparison/<dataset>/<method>/<模型>/<日期>/`，见该目录 README。新生成的这些运行目录默认不发布；已有 `spider_885/` 精选回放材料单独保留。

对照方法同样启用完整记录，但轨迹内容由各方法自身实现决定，包括可用的验证、检索、反馈、修正与模型交互事件；不等同于 PROVE 四阶段。Maple 无需模型的规则分支可有空 `model_log`。对照方法另保存 `health.json`；评分目录的 `predictions.jsonl` 仅用于独立重评分，不重复存放详细轨迹。
