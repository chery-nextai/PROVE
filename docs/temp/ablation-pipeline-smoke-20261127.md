# 消融pipeline真实冒烟（2026-11-27）

模型Qwen38-27B；两个数据集×四种方法，各前1题、运行1次。不是论文全量结果。

| 数据集 | 方法 | 技术检查 | 状态 | 官方/Chery答对数 |
| --- | --- | --- | --- | --- |
| spider | prove | 通过 | {'abstained': 1} | 1/1；1/1 |
| spider | without_task_grounding | 通过 | {'abstained': 1} | 1/1；1/1 |
| spider | without_adaptive_probes | 通过 | {'abstained': 1} | 1/1；1/1 |
| spider | efr | 通过 | {'execution_only_delivery': 1} | 1/1；1/1 |
| bird-sqlite | prove | 失败 | {'model_error': 1} | 0/1；0/1 |
| bird-sqlite | without_task_grounding | 失败 | {'model_error': 1} | 0/1；0/1 |
| bird-sqlite | without_adaptive_probes | 通过 | {'abstained': 1} | 0/1；0/1 |
| bird-sqlite | efr | 失败 | {'model_error': 1} | 0/1；0/1 |

139项回归测试通过；20份Gold评分输入哈希核对一致；实际配对分析脚本验证通过。Spider四种方法全部技术通过，BIRD仅without_adaptive_probes技术通过；完整PROVE、without_task_grounding、EFR为模型传输错误。所有8组均保存轨迹与有效评分，失败回退不视为方法成功。

新入口：experiments/ablation/pipeline.py，具体执行方法在脚本开头及本目录README。默认1题、1次；--full才全量，--date控制日级目录，--resume只允许原配置续跑。旧run_components.py已替换。

轨迹：trajectories/<dataset>/<method>/<model>/<date>/。评分：experiments/ablation/<dataset>/<method>/<model>/<date>/。COVER未修改；不为绕过超时调整模型、超时参数或候选。
