# 消融实验

入口为 `pipeline.py`，复用 comparison/generalization 的同一修复与评分流程。原来的 `run_components.py` 已由此入口替代，避免保留两个行为不同的入口。完整命令也写在 pipeline.py 文件开头。

| 方法参数 | 作用 |
| --- | --- |
| prove | 完整 PROVE |
| without_task_grounding | 不调用任务约束提取，其余原有流程保持 |
| without_adaptive_probes | 移除自适应探针 |
| efr | 执行反馈迭代修复对照 |

消融策略迁移依据为 COVER 的 `experiments/ablation study/policies.py`、`full_repeats.py`；运行编排为PROVE新入口。策略复用 `src/prove/experiments/policies.py` 与核心实现；不复制新算法，不读取COVER运行时代码，不修改COVER。来源记录见 `docs/provenance/experiment-cover-sources-20261126.json`。

## 使用步骤

1. 在 PROVE 根目录执行，先准备 Spider/BIRD SQLite 数据库，安装项目，并导出 `PROVE_MODEL`、`PROVE_BASE_URL`、`PROVE_API_KEY`。实际模型来自环境变量，不自动固定27B，不使用仅命名目录的model-tag。

成功标志：项目可导入，数据库文件就绪，模型环境配置完整。

2. 查看计划，不调用模型或写结果：

```bash
.venv/bin/python experiments/ablation/pipeline.py
```

成功标志：显示两个数据集×四种方法，共8组，每组1题；轨迹与评分指向下面的新目录。

3. 运行冒烟。此步骤会向端点发送题目、schema和证据并产生推理费用；仅查询已准备的数据库：

```bash
.venv/bin/python experiments/ablation/pipeline.py --execute
# 也可选择范围
.venv/bin/python experiments/ablation/pipeline.py \
  --datasets spider --methods prove without_task_grounding --execute
```

不要依次执行以上两条命令到同一日期目录；示例展示两种可选范围。
成功标志：pipeline.json 的 state=completed、technical_smoke_pass=true、valid=true；usage.json 完成题数等于预期。评分有效但模型失败仍判技术失败。单题准确率不代表论文效果。

4. 全量运行须显式增加 `--full`，并替换未占用日期：

```bash
.venv/bin/python experiments/ablation/pipeline.py --full --date YYYY-MM-DD --execute
```

默认每组合只运行1次，不自动重复3次。全量和1题冒烟不能共享一个日期目录。同配置中断后，原命令保留原日期增加 `--resume`；输入、模型、实现或配置改变会拒绝续跑。完整PROVE或EFR轨迹若已被comparison生成，同日期也不能覆盖。每个组合失败保留文件，继续其他组合；最终命令以非零状态报告失败。

## 输出与配对分析

- 轨迹：`trajectories/<dataset>/<method>/<实际模型>/<日期>/`，包含 cases.jsonl、manifest.json、usage.json。
- 评分：`experiments/ablation/<dataset>/<method>/<实际模型>/<日期>/`，包含 pipeline.json、summary.json、report.md及独立Gold子目录。
- Spider：official、ts、chery；BIRD SQLite：official、chery。同一份修复结果多次评分，不重复调用模型。

`analyze_paired.py` 读取完整PROVE和变体的评分 evaluation.jsonl，对同题比较。以下路径替换为对应实际评分文件：

```bash
.venv/bin/python experiments/ablation/analyze_paired.py \
  --full /path/to/prove/official/evaluation.jsonl \
  --variant /path/to/without_task_grounding/official/evaluation.jsonl \
  --output /path/to/new-paired-analysis.json
```

成功标志：输出 gained/lost/unscoreable 题号；必须同数据集、同Gold、相同题号集合。gained指变体正确而完整PROVE错误，lost指变体错误而完整PROVE正确。评分先看report.md，再查具体题号与轨迹，不单凭模型调用成功判断修复正确。
