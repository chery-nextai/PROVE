# Self-Refine（SQL 任务适配）

本目录提供固定候选 SQL 的 Self-Refine 协议适配，**不是官方已发表的 SQL 专用实现或官方 SQL 实验复现**。Self-Refine 原论文使用同一个模型生成反馈并迭代改进输出；官方代码包含若干任务实例，没有 SQL 任务入口。

## 阅读顺序

1. `provenance.json`：上游精确提交、许可证、参考文件哈希，以及全部适配说明。
2. `repair.py`：本目录独立实现；`Feedback`、`Revision` 两个契约和 `repair()` 反馈—修订循环。
3. `upstream/readability.py`：未修改的上游任务示例，用于检查 critique → fix 的迭代顺序，不会被执行。
4. `../../tests/test_self_refine.py`：离线结构化响应、预算与失败保留行为测试。

## 输入、循环与输出

入口为 `from topline.methods.self_refine import repair`。接口与公共 runner 对齐：

```python
result = repair(item, database, client, max_rounds=3)
```

`item` 只允许 `qid`、`db_id`、`question`、`candidate_sql`、可选文本映射 `context`。gold、难度和正确性等评估信息禁止进入在线修复。

过程：执行初始候选 → 读取 DDL schema → 自反馈 → KEEP 停止，或 REVISE 后生成完整 SQL → 只读执行 → 可执行则更新当前 SQL → 下一轮。反馈、修订及失败提案的历史保留在后续输入中。没有主动探针、独立题意抽取、语义 Auditor 或 PROVE 的四阶段控制器。

所有模型调用（含 JSON 校验重试）使用传入 `prove.models.Client` 的共享实际请求预算；schema 和 SQL 执行使用本题的数据库包装器计数。模型或资源失败返回最近可执行候选（若尚未更新则返回原候选）。每轮两次模型调用，但 KEEP 只需一次；达到轮数或预算就停止。

## 与上游的区别必须保留在论文中

- 固定候选替代初始生成，原始生成成本不计入修复。
- SQL 提示词为本适配新写；使用 JSON schema 的反馈/SQL 响应，与上游任务的自由文本提示不同。
- 题目、DDL、执行样本是 SQL 特定输入；不调用模型以外的语义判定器。
- `KEEP` 是本 SQL 任务的停止契约；上游示例的停止方式依任务不同，所附 readability 示例执行五个固定轮次。
- 新增“仅可执行才更新”的交付护栏：这是 SQL 任务适配，不是原文通用任务协议已有的规则，更不代表语义复核。
- `verified_units` 始终为 0。`self_assessed_keep` 只表示模型自评停止；`adopted` 只表示可执行 SQL 被更新。两者都不代表官方评分正确。

## 验证

从 PROVE 根目录运行：

```bash
python -m pytest -q topline/tests/test_self_refine.py
```

成功标志：所有测试通过；不需要账号，不发送模型请求。测试涵盖 KEEP、改写后再次反馈、坏 SQL/写操作拒绝、模型与数据库预算、JSON 重试计费、失败保留已更新候选及 gold 隔离。

上游：[代码](https://github.com/madaan/self-refine)、[论文](https://arxiv.org/abs/2303.17651)。参考原文和 Apache-2.0 许可证位于 `upstream/`。本目录未运行上游任务、未声称重现其论文成绩。
