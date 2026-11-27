# 本地验证状态

更新：2026-11-25。已完成到固定候选技术冒烟，尚未启动全量三次重复；以下不是论文全量结果。COVER 未修改，许可证及发布仍保留待办。

## 已完成

- SQLens 已替换为 Self-Refine SQL 适配；方法矩阵为 unchanged、EFR、Self-Refine、MapleDoctor、PV-SQL、PROVE。
- 核心和 topline 的109项离线测试在 Python 3.14 主环境与 Python 3.12 Maple隔离环境均通过；导出与资源层完成独立审查。
- 原矩阵322次模型请求，Maple补跑2次，EFR超时复查2次，另行协议诊断4次，共330次请求尝试。超时用量未知，不将缺失tokens记为零。
- Maple资源已恢复为官方原版权重的本地FP32 ONNX重导出；并非失效GCS包的字节等价恢复。42/42题补跑无服务或预算失败；题内向量检索1次，另有禁网真实Qdrant查询检查。

## 冒烟结果

选题为冻结顺序每库前题，Spider多数为容易题，不能据此判断方法优劣。

| 数据集 | 方法 | 修复前正确 | 修复后正确 | 改对 | 改坏 | 技术状态 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Spider（20题） | 五种修复方法均相同 | 19 | 19 | 0 | 0 | 均通过 |
| BIRD（22题） | EFR | 18 | 19 | 1 | 0 | qid0请求超时 |
| BIRD（22题） | Self-Refine | 18 | 19 | 1 | 0 | 通过 |
| BIRD（22题） | Maple | 18 | 17 | 0 | 1 | 通过；qid383改坏 |
| BIRD（22题） | PV-SQL | 18 | 17 | 0 | 1 | qid149/150/163预算耗尽 |
| BIRD（22题） | PROVE | 18 | 19 | 1 | 0 | qid296预算耗尽 |

所有失败均保留。PROVE另有unanchored_requirements、checkpoint_verified_partial各一题，保持原状态，不称完整验证成功。Spider的TS和official gold本小样本计数相同；TS在这里是gold来源，评分仍是单库执行比较，不能冒称多实例test-suite指标。

Maple使用Python3.12隔离环境，其他方法原运行使用Python3.14，部分依赖版本也不同，各自记录环境；这不是统一环境正式全量表。已在原矩阵共同评分环境额外重评分Maple，逐项计数一致。

## Maple模型与资源

官方来源：[BAAI/bge-small-en](https://huggingface.co/BAAI/bge-small-en)，固定提交2275a7bdee235e9b4f01fa73aa60d3311983cfea。完整13文件通过官方Git blob/LFS身份核验。仓库内methods/maple/bge-small-en-source.json固定来源，导出前逐项核验，包括嵌套Pooling配置，拒绝symlink。

methods/maple/export_onnx.py仅加载本地safetensors，不反序列化pickle；FP32/opset17、动态batch/sequence、CLS加L2归一化，不额外添加query前缀。禁网真实比较PyTorch/ORT/FastEmbed0.3.6，固定raw atol和rtol均1e-4，归一化maxabs上限1e-5、余弦下限0.99999；实际归一化maxabs1.49e-7，测试样例相似度完整排序一致。这不证明所有输入或与GCS字节等价。

实际缓存：topline/.cache/fastembed-reexport-v2/fast-bge-small-en。export-manifest.json记录来源锁、源/产物/脚本哈希、依赖和数值证据。步骤见methods/maple/export_onnx.md。

| 数据集 | 库 | 集合 | 值文档 | 本次索引准备耗时 |
| --- | ---: | ---: | ---: | ---: |
| Spider | 20 | 106 | 24,865 | 28.70秒 |
| BIRD SQLite | 11 | 235 | 502,622 | 901.24秒 |

耗时不含下载、导出、此前尝试和运行preflight。31库SQLite前后哈希不变；两个实际索引在补跑后与setup记录的全部文件哈希一致。静态准备每查询1,000,000行/30秒，任务查询仍按统一20,000行/5秒；任何准备SQL失败均阻断，不能静默略列。

首批向量前绑定模型与依赖；逐库绑定数据库、mining实现和setup限制，验证精确文档集/count及命名384维Cosine向量。拒绝无来源非空索引和不受控同名全局模型缓存。早期无来源索引保留旧目录但不作为运行资源；resources-planning.json仅为历史旧分类器规模估计。

## EFR超时诊断

原qid0与独立复查均两次120秒超时；原失败未覆盖。同消息、同模型和参数的wire对照仅改变response_format，共同payload哈希完全相同：严格json_schema在60秒超时，json_object在4.58秒返回且通过同一Revision契约的本地校验。

这支持排查该请求与结构化输出模式的交互；服务端具体根因尚未确认，不能泛化为全部请求不支持Schema。诊断输出未替换基线，未私自给EFR改协议。此前提示词不同的探索仅作历史记录，不用于因果归因。

## 证据入口

- outputs/comparison-smoke-r1/：原矩阵及Maple历史资源阻断，逐题结果、调用量与评分。
- outputs/maple-spider-smoke-v2/、outputs/maple-bird-sqlite-smoke-v2/：Maple补跑；main-env-score-*为共同环境重评分。
- outputs/maple-spider-setup-v2/、outputs/maple-bird-setup-v2/：完整索引准备健康及逐库记录。
- outputs/maple-real-retrieval-check.json：禁网真实Qdrant查询。
- outputs/maple-v2-implementation.tar.gz及maple-v2-implementation-snapshot.json：BIRD补跑时的冻结源码身份；后续来源清单和文档更新不覆盖历史身份，源码改变后不能对旧运行使用--resume。
- outputs/maple-environment-v2.txt：隔离环境完整版本。
- outputs/efr-bird-q0-timeout-recheck-v2/、outputs/efr-bird-q0-wire-diagnostic-v2/：独立超时复查与仅改wire格式的诊断。

.cache和outputs不进入Git或发行包。补跑与诊断各自独立保存，不选择性覆盖原结果。

## 全量前门槛

1. 排查端点对严格Schema请求的处理；若改传输协议，统一声明、冻结配置并重跑受影响方法，不能只替换有利样例。
2. 确认统一预算耗尽是否保留为实验条件；若增额，对所有方法冻结共同配置。
3. 冻结统一运行环境、部署和费用估算后进入全量三次重复，目前未启动。
4. 发布前解决PROVE许可证与Maple上游许可确认，目前未发布GitHub。

整合证据清单：outputs/smoke-inventory-2026-11-25/report.md及results.json，明确标记为跨运行技术库存，保留各来源与哈希，不当作统一环境正式实验。
