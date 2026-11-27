# 同一候选池的 SQL 修复对比

这里保存 PROVE 论文的同行方法适配、来源核验、运行配置和复现入口。目标是在同一批初始 SQL、同一数据库、同一修复模型与调用上限下，比较 **MapleDoctor、PV-SQL、Self-Refine、EFR 和 PROVE**；`unchanged` 是不修改 SQL 的零调用对照。SQLens 不纳入本次复现。

实际完成的检查、冒烟证据和阻断项见 [STATUS.md](STATUS.md)。

这些对比属于 **fixed-candidate / budgeted adaptation（固定外部候选、受统一预算约束的适配）**。原作者的生成阶段、训练配置、专用资源及原生预算可能不同；不能把这里的结果称为原论文分数的原样复现。每个方法的适配与限制见其 README 和来源清单，关键组件缺失时不得当成完整方法评分。

## 目录

| 位置 | 职责 |
| --- | --- |
| `protocol.py` | 校验冻结输入和数据文件，生成无 gold 的固定题目清单 |
| `runtime.py` | 相同候选校验、独立数据库边界、预算和恢复、实现身份绑定 |
| `common.py` | 保留上游消息的自由文本模型传输与逐次请求记账 |
| `analysis.py` | 配对输入检查、运行健康计数 |
| `suite.py` | 完整方法矩阵、独立重复和评分，不选择最好一次 |
| `resources.py` | 显式 Maple 本地资源构建、身份核验与缺项阻断 |
| `methods/maple/` | MapleDoctor / MapleRepair 规则链和资源适配 |
| `methods/pv_sql/` | 官方 PV-SQL 源码及固定候选适配 |
| `methods/self_refine/` | 通用 Self-Refine 的 SQL 任务适配 |
| `configs/` | 冒烟、全量参数和实验矩阵 |
| `tests/` | 无网络回归验证，保护规则、预算、隔离和回退 |
| `outputs/` | 本机运行证据，不进入 Git 或发行包 |

`run_items` 仅复用 PROVE 的存储、并发和检查点；三种外部方法不进入 PROVE 的 grounding/proposal/review 控制器。`prove` 和 `efr` 直接使用主项目已核验实现，不再复制一套算法。

## 安装和离线检查

从 PROVE 根目录执行。安装会在当前虚拟环境安装依赖；不修改 COVER。大数据库按主项目 `data/README.md` 准备。

```bash
python -m pip install -e '.[test]'
python -m pytest -q tests topline/tests
python -m topline --help
```

成功标志：测试通过，帮助列出 prepare/run/evaluate/suite。这里的独立 `topline` 是源码工作区入口，需在 PROVE 根目录执行；仅安装核心 wheel 不包含这套源码实验入口。

## 先冻结同一批输入

下面只读校验输入和大型数据库哈希，写一个新的本机输出目录，不调用模型。Spider 每库第一题、BIRD 每库前两题，选题不依赖正确性标签。

```bash
python -m topline prepare --protocol smoke --output topline/outputs/smoke-inputs
```

成功标志：manifest 显示 Spider 20 题、BIRD 22 题；JSONL 仅含题目、允许的上下文和初始候选。已有目录拒绝覆盖。`--protocol full` 使用完整 1034 / 500 题。

## 运行单个方法

模型配置使用主项目的 `PROVE_BASE_URL`、`PROVE_MODEL`、`PROVE_API_KEY` 环境变量，不自动读取 COVER 或把凭据复制到仓库。真实运行会发送题目、schema 和数据库证据到端点，并可能产生费用。

```bash
python -m topline run --dataset bird-sqlite --method self_refine \
  --tasks topline/outputs/smoke-inputs/bird-sqlite.jsonl \
  --settings topline/configs/smoke.json \
  --output topline/outputs/bird-self-refine-smoke-r1
```

成功标志：所有选中题目保存到 cases.jsonl；usage.json 记账，health.json 区分保留、采纳及服务错误。CLI 正常退出不等于无失败，必须检查 health。`--resume` 只恢复相同实现、设置、题目、模型与数据库；已经保存的失败不自动重跑。其他方法使用 `--method` 替换，Maple 资源须先核验准备，不允许静默禁用检索。三种方法的可配置参数及资源要求以各方法 README 为准。

## 完成后独立评分

评分读取 gold，但修复方法不读取。评分只执行只读 SQL，不调用模型；不改 gold、数据库或评估算法。

```bash
python -m topline evaluate --dataset bird-sqlite \
  --cases topline/outputs/bird-self-refine-smoke-r1/cases.jsonl \
  --output topline/outputs/bird-self-refine-smoke-r1-official
```

成功标志：评估 manifest 为 completed，summary.json 和逐题结果完整。Spider 用 `--gold ts` 为论文主口径，并用默认 official 补充评分。官方单库执行匹配不等于语义正确性，也不是多实例 test-suite 指标。预存百分比与现算比率不能仅因数值接近就认定等价；本项目不擅自加入浮点容差。

## 完整实验的边界

先完成资源审查、离线测试、42题技术冒烟和实际调用量估算，再冻结部署版本进入全量。高级 suite 的历史完整矩阵是 5 个修复方法 × (1034+500) 题 × 3 次 = 23,010 题次；unchanged 仅需保存一次。调用次数、费用与耗时不等于题次数量。技术不完整的基线列为 blocked，而不是用少组件版本填补主表。

所有方法报告 EX、改对数、改坏数、修复率和误修率，另报告实际模型/数据库调用、tokens、耗时和失败；不可只报告最好一次或只保留成功题。原生预算与统一预算结果分表；人工构建的 Chery-SQL 只作补充分析。

## 高级历史矩阵入口（非默认推荐）

日常复现使用 `experiments/comparison/pipeline_baselines.py`，一次运行每个选定方法/数据集，不自动重复三次。以下 `suite` 保留历史三次协议，与分类 pipeline 是不同的显式选择。

### 一次运行完整矩阵

以下会真实调用模型，冒烟每个数据集每方法一次；`full` 会执行三次重复，计算量显著更大。默认并发8、每题LLM上限6次/数据库30次，重试也计数。所有结果分别落盘。

```bash
python -m topline suite --protocol smoke --output topline/outputs/comparison-smoke-r1
# 完成资源准备及成本核验后，使用相同冻结输入进入全量：
python -m topline suite --protocol full --output topline/outputs/comparison-full
```

Maple资源JSON见configs/maple-resources.example.json。单方法使用 `run --method maple --options <资源JSON>`；矩阵使用 `suite --options <JSON>`，该JSON结构为 `{"maple": {"path": "...", "model_cache": "...", "embedding_model": "BAAI/bge-small-en"}}`。其他方法不依赖Qdrant。资源缺失会在Maple模型调用前阻断并列为blocked_or_failed，继续保存其他方法结果，最后以非零退出码表示矩阵尚未完整通过；不可将其说成全部方法通过。

## 本轮资源记账约定

各非unchanged方法首先真实读取一次共享schema接口，计入本题DB预算；Self-Refine后续相同schema查询缓存命中，PV元数据内部PRAGMA属于这次快照而不重复收费，PROVE/EFR/Maple也不再获得免费schema。Maple静态值/索引准备属于独立setup，额外报告查询、耗时、向量数和检索请求。预算计的是接口请求，不是底层sqlite连接数或每条内部PRAGMA。

这个统一约定在topline公共层实现，不改主项目论文基线代码或旧账本。因此新比较的DB调用量不能与历史论文资源表直接拼接。所有预处理差异、缺项和内部成功标志仍需单独解释。

Maple 的 `setup_row_limit` / `setup_timeout` 可在资源 JSON 显式设置，必须与索引准备的 `--row-limit` / `--timeout` 保持一致；会绑定到资源身份。示例把静态准备上限设为 1,000,000 行，逐题查询仍使用统一配置的 20,000 行。历史 resources-planning.json 仅是旧分类器下的规模估计，不表示当前完整资源核验已通过。

不同数据集使用独立索引时，suite 的资源 JSON 支持 `{"maple":{"spider":{...},"bird-sqlite":{...}}}`；两套子配置都要完整提供。单方法 run 仍直接读取一个数据集的资源配置。Maple 当前通过官方原始权重的本地 FP32 ONNX 重导出恢复加载，明确区别于已失效的 GCS 包；详见 methods/maple/export_onnx.md。

2026-11-26：`evaluate --gold chery` 支持 Spider 和 BIRD SQLite 的 Chery-SQL 重评分；官方口径仍为默认。八套数据的 gold 路径、原生方言参数、来源质量限制见 `evaluation/gold_sql/chery_sql/README.md`。本轮三方法结果与来源审计见 `outputs/chery-integration-20261126/report.md`。已完成的 suite 不应因评分入口代码更新而重新 resume 或推理，使用独立 evaluate 输出目录即可。
