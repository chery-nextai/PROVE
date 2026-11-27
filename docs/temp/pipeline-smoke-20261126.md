# 新路径真实冒烟结果（2026-11-26）

实际模型：Qwen38-27B。Spider、BIRD SQLite 各前1题，每种方法各运行1次；这只能验证流程，不能代表全量准确率。

轨迹：`trajectories/<dataset>/<method>/<model>/<YYYY-MM-DD>/`。评分：`experiments/comparison/<dataset>/<method>/<model>/<YYYY-MM-DD>/`。

| 数据集 | 方法 | 技术检查 | 状态 | trace事件 | 模型调用 | DB调用 | 官方/Chery答对题数 |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| bird-sqlite | efr | 失败 | {'model_error': 1} | 2 | 2 | 2 | 0/1；0/1 |
| bird-sqlite | maple | 通过 | {'completed': 1} | 3 | 0 | 3 | 0/1；0/1 |
| bird-sqlite | prove | 失败 | {'model_error': 1} | 4 | 3 | 1 | 0/1；0/1 |
| bird-sqlite | pv_sql | 通过 | {'completed': 1} | 6 | 4 | 7 | 0/1；0/1 |
| bird-sqlite | self_refine | 通过 | {'self_assessed_keep': 1} | 2 | 1 | 2 | 0/1；0/1 |
| spider | efr | 通过 | {'execution_only_delivery': 1} | 2 | 1 | 3 | 1/1；1/1 |
| spider | maple | 通过 | {'completed': 1} | 3 | 0 | 3 | 1/1；1/1 |
| spider | prove | 通过 | {'abstained': 1} | 4 | 2 | 1 | 1/1；1/1 |
| spider | pv_sql | 通过 | {'completed': 1} | 4 | 1 | 3 | 1/1；1/1 |
| spider | self_refine | 通过 | {'self_assessed_keep': 1} | 2 | 1 | 2 | 1/1；1/1 |

四个对照方法均保存了各自实现产生的过程轨迹。Maple 本题走规则分支，无模型调用，因此 model_log 为空。失败日志也完整保留。

共核对 25 份 Gold 评分 manifest 的输入哈希；127 项回归测试通过。Spider 的 TS-SQL 评分也已完成，均为 1/1。

BIRD PROVE、EFR 出现模型传输错误；PROVE 两次请求各约120秒超时。对应结果虽能完成Gold评分，技术冒烟仍判为失败，不宣称模型修复成功。未修改默认超时、模型或原始候选来绕过失败。

前一轮指定的5个冒烟目录已删除，删除文件清单与哈希保存在 `docs/provenance/superseded-smoke-deletion-20261126.json`。历史全量结果保留，COVER 来源代码哈希核对未变。

详细机器可读结果：`docs/provenance/method-layout-live-smoke-20261126.json`。
