# 效率与预算实验一体化 pipeline

对应论文§V-E。三个执行入口都将修复与独立评分、分析串起来，复用已有核心和评分器，不修改COVER。实际执行命令及成功标志也写在各入口文件开头。

| 入口 | 默认冒烟 | --full范围 | 自动产物 |
| --- | --- | --- | --- |
| pipeline_resources.py | Spider/BIRD SQLite × PROVE/EFR，各前1题 | 两个完整基准，各方法1次 | 多Gold评分、调用/tokens/P50/P95统计 |
| pipeline_budget.py | 按冻结顺序，每个数据集首个矩阵实例 | 原60+60题 × 10预算配置，共1200实例 | 多Gold评分、cells.json、Figure6 PDF/SVG/PNG |
| pipeline_interactions.py | 按冻结顺序，每个数据集首个矩阵实例 | 原60+60题 × 49参数配置，共5880实例 | 多Gold评分、cells.json、Figure7 PDF/SVG/PNG |

**预算与交互的 --full 是完整探索矩阵，不是全基准测试。** 保留COVER原题号、配置和提交顺序；不以前60题或其他题替代。最大模型请求分别7680、47880。冒烟只验证技术链路，不绘论文曲线；完整且技术/评分通过、所有cell各60题可评分才绘图。完整绘图环境须安装matplotlib。

## 使用

1. 在PROVE根目录，准备数据库并导出 PROVE_MODEL、PROVE_BASE_URL、PROVE_API_KEY。论文使用Qwen3.8-27B，入口不以标签假装切换端点。成功标志：实际模型环境、数据库就绪。

2. 只看计划，不请求模型、不写结果：

```bash
.venv/bin/python experiments/efficiency/pipeline_resources.py
.venv/bin/python experiments/efficiency/pipeline_budget.py
.venv/bin/python experiments/efficiency/pipeline_interactions.py
```

成功标志：资源显示4个单题组合，两个矩阵各显示2实例。

3. 真实冒烟会将题目/schema/证据发送给模型并产生费用，只读查询数据库。选择所需入口，不需要再单独调用评分脚本：

```bash
.venv/bin/python experiments/efficiency/pipeline_resources.py --execute
.venv/bin/python experiments/efficiency/pipeline_budget.py --execute
.venv/bin/python experiments/efficiency/pipeline_interactions.py --execute
```

资源入口可用 `--datasets spider --methods prove` 筛选；`--limit N` 在资源入口表示每数据集前N题，在矩阵入口表示每数据集前N矩阵实例。默认每组合运行1次。

成功标志：pipeline.json中state=completed、technical_smoke_pass=true、valid=true；优先看report.md和summary.json。资源还生成resources.json。模型失败后的回退SQL可评分不表示技术通过，错误记录会保留。

4. 完整实验加 `--full --date YYYY-MM-DD --execute`，日期替换为未占用日期，不能覆盖冒烟目录。同配置中断后使用原日期增加 `--resume`。矩阵若有started记录但无最终响应，拒绝自动重发该请求，需先调查，避免失联调用重复计费。同日同类同模型只能存同一配置。

## 输出

资源评分：`experiments/efficiency/resources/<dataset>/<method>/<model>/<date>/`。
资源轨迹：`trajectories/efficiency/resources/<dataset>/<method>/<model>/<date>/`。使用独立效率前缀，避免同日comparison/ablation配置碰撞。

预算/交互评分与图：`experiments/efficiency/<budget或interactions>/<model>/<date>/`；下设 `<dataset>/<参数配置>/` 的predictions、Gold评分与summary。顶层pipeline.json、summary.json、report.md、cells.json和完整实验figures/统一管理。
预算/交互轨迹：`trajectories/efficiency/<budget或interactions>/<model>/<date>/`，保留原counterbalanced全局矩阵manifest、cases.jsonl和逐实例检查点；矩阵含同一题的多种配置，不能直接当普通单方法cases评分。子记录按数据集/参数配置/题号保存。

Spider自动评估official/ts/chery；BIRD评估official/chery。论文Figure6/7使用Spider TS-SQL、BIRD官方评分；其他Gold作为补充，不替换绘图口径。

## 论文边界与辅助脚本

- 资源入口每组合只运行1次，不能写成论文三次平均或均值±标准差。需要重复统计时应显式准备独立日期结果，按同数据集/方法/模型分组比较，不自动重复3次。
- resources.json只统计最终任务日志，不能还原完整orphan/inflight HTTP账本。known_tokens只是已知部分，结合usage_missing_calls判断；缺失tokens不等于零成本。P95使用与COVER相同的lower-order定义。
- 参数更多或预算更大不保证EX改善；论文两张图是探索性观察，不能由子集认定最优配置。
- 本目录仅保留三个pipeline入口、说明与实验结果。绘图实现位于 `experiments/shared/plot_sweeps.py`，资源统计位于 `experiments/shared/report_resources.py`，由pipeline自动调用，也可用于已有结果的离线处理。重复的 `analyze_sweep.py` 已删除，评分与汇总统一由共享pipeline完成。旧run_resources/run_budget/run_interactions入口已替换。
- 配置：configs/repair_settings.json、configs/experiments/exploratory_qids.json；矩阵校验记录：docs/provenance/experiment_matrix_identity.json。
