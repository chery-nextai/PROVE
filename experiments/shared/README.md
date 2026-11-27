# 论文实验共享模块

本目录提供实验编排、评分与分析的公共实现，不存放数据、模型凭据或运行结果。PROVE修复算法位于 [src/prove](../../src/prove/)，评分算法位于 [src/prove/evaluation](../../src/prove/evaluation/)；这里调用它们，不另写一套算法。

复现者优先使用各实验目录的pipeline入口。只有需要修改实验组织、对已有预测重新评分或离线整理结果时，才需要直接操作本目录。

## 模块分组与论文关联

| 分组 | 模块 | 职责 | 对应论文 |
| --- | --- | --- | --- |
| 执行编排 | [repair_pipeline.py](repair_pipeline.py) | 修复、轨迹、多Gold评分、身份检查及续跑 | 主结果Table IV、消融Table V；其他pipeline的基础流程 |
| 执行编排 | [generalization_pipeline.py](generalization_pipeline.py) | 按类别选择数据集与实际模型端点，调用基础流程 | §V-C / Figure 5 |
| 执行编排 | [efficiency_pipeline.py](efficiency_pipeline.py) | 资源和矩阵实验、自动评分、统计与完整曲线绘制 | §V-E / Figure 6、7 |
| 参数实验 | [budget_parameters.py](budget_parameters.py) | COVER原10组预算配置和交错提交顺序 | Figure 6 |
| 参数实验 | [sensitivity_parameters.py](sensitivity_parameters.py) | 49组参数配置、约束及矩阵顺序 | Figure 7 |
| 参数实验 | [sensitivity_runtime.py](sensitivity_runtime.py) | 隔离需求数、探针数、样本行数等变体，避免修改默认算法模块 | 参数敏感性实验 |
| 参数实验 | [sweep.py](sweep.py) | 执行冻结题号矩阵、记录逐实例结果及配置身份 | Figure 6、7的原始实验记录 |
| 独立评分 | [scoring.py](scoring.py) | 将一份已保存预测对多套Gold评分 | 官方、TS-SQL、Chery-SQL对比及案例核验 |
| 独立评分 | [score_matrix.py](score_matrix.py) | 批量查找矩阵中cases.jsonl，再调用scoring | 已有普通运行矩阵的重评分 |
| 统计绘图 | [report_resources.py](report_resources.py) | 从完整逐题记录计算调用、已知tokens、P50与lower-order P95 | §V-E资源开销 |
| 统计绘图 | [plot_sweeps.py](plot_sweeps.py) | 从完整已评分cell生成PDF/SVG/PNG | Figure 6、7 |
| 统计汇总 | [summarize.py](summarize.py) | 汇集评分summary，保留各次运行与分母 | 实验结果整理，不自动合并不同配置 |
| 统计汇总 | [repeat_statistics.py](repeat_statistics.py) | 对显式指定的匹配重复运行计算EX均值、样本标准差 | 需要重复实验的统计报告 |

`__init__.py` 仅标识Python包，不是实验入口。

## 调用关系

```text
comparison/pipeline_spider_dev.py、pipeline_bird_sqlite.py
    └── repair_pipeline.py → PROVE CLI → 核心修复 → 独立Gold评分器
ablation/pipeline.py
    └── repair_pipeline.py（指定完整方法或消融变体）
generalization/*/pipeline.py
    └── generalization_pipeline.py → repair_pipeline.py
效率三个pipeline
    └── efficiency_pipeline.py
        ├── 资源：repair_pipeline.py → report_resources.py
        └── 预算/交互：sweep.py → 独立Gold评分器 → plot_sweeps.py
                          ├── budget_parameters.py / sensitivity_parameters.py
                          └── sensitivity_runtime.py
```

comparison的 `pipeline_baselines.py` 直接调用 `topline.runtime` 执行各对照方法，再调用同一核心评分器；并非所有对照算法都经过repair_pipeline。案例脚本也按自身任务调用回放或CLI，不应把本目录理解为所有代码必须经过的总入口。

## 使用方式

所有命令在PROVE根目录执行。普通运行的执行步骤、费用说明、默认冒烟范围、输出目录和成功标志见对应说明：

- [主方法与对照](../comparison/README.md)
- [泛化实验](../generalization/README.md)
- [消融实验](../ablation/README.md)
- [效率实验](../efficiency/README.md)
- [案例研究](../case_studies/README.md)

如需对已有轨迹重新评分，先查看帮助：

```bash
.venv/bin/python experiments/shared/scoring.py --help
.venv/bin/python experiments/shared/report_resources.py --help
.venv/bin/python experiments/shared/plot_sweeps.py --help
```

成功标志：帮助正常显示，不运行模型或数据库、不写结果。独立评分实际执行时会只读查询数据库并写新评分目录，不调用模型。资源统计和绘图读取已有文件，不产生推理费用；输出须按工具要求使用新路径。

## 配置、来源与复现边界

- 共享配置位于 [configs](../../configs/README.md)；实验题号位于 [exploratory_qids.json](../../configs/experiments/exploratory_qids.json)。配置与提交顺序校验见 [experiment_matrix_identity.json](../../docs/provenance/experiment_matrix_identity.json)，迁移来源见 [来源记录](../../docs/provenance/experiment-cover-sources-20261126.json)。运行不依赖COVER目录。
- Gold只用于修复后的独立评分，不进入在线修复输入。续跑核对输入、模型、配置及实现身份，拒绝将变更后的实验混入旧结果。
- Figure 6、7对应每数据集原60题的探索性实验。冒烟不能生成论文完整曲线，完整矩阵也不等于全基准实验；绘图要求每cell有60题且全部可评分。
- 资源统计来自最终保存的逐题日志，无法还原失联或在途HTTP请求账本。known_tokens只表示已知部分，须结合usage_missing_calls；耗时受服务负载与并发影响。
- repeat_statistics会核对指标、Gold、题数和候选答对数，但不会自动证明模型、方法、输入和设置完全相同；合并前仍须核对各manifest。单次运行的样本标准差为null，不伪造三次统计。
- score_matrix适用于每次运行具有唯一qid的普通cases矩阵；预算/交互中的同一题包含多种参数，必须由效率pipeline按数据集和参数配置拆分后评分，不能把总cases直接当普通预测文件。
- 本目录模块被测试覆盖不等于论文所有付费全量实验已经重新运行；运行完成也不等于修复有效。应同时检查技术状态、评分有效性、准确率及轨迹证据。
