# 论文案例研究

本目录原名 `experiments/cases`，现改为 `case_studies`。这里保存论文案例的回放、重跑、证据整理与构造演示脚本；运行轨迹本身仍在 `trajectories`，不与主结果、泛化、消融准确率实验混淆。每个脚本开头均提供执行命令、成功标志及复现边界。

| 脚本 | 论文关联 | 输入与产物 | 证据边界 |
| --- | --- | --- | --- |
| replay_intro.py | Introduction / Figure 1，Spider qid885 | 读取精选回放包与Spider数据库，打印一致性结果 | 真实响应离线回放；不含图示join-only分支，不是新端点推理 |
| run_selected_cases.py | §V-F / Table VI及正文残留错误 | 当前候选、模型、数据库 → 指定题号新轨迹 | 重跑可能不同于论文；不自动评分 |
| export_repair_cases.py | §V-F / Table VI及残留错误证据 | 八数据集完整轨迹 → 11个指定案例及来源哈希 | 导出后仍需评分与人工核对叙述；不是11个成功修复 |
| run_salesflow.py | §VI工业案例 | 调用者提供隔离业务SQLite快照 → PROVE新轨迹 | 原生产快照和历史响应未公开，不能独立复现生产效果 |
| reproduce_public_error_patterns.py | 辅助解释§VI错误模式 | 公开数据库、构造SQL → 两个错误模式验证结果 | 不调用PROVE，不是生产案例或修复效果证据 |

## 如何运行

1. 在PROVE根目录执行并准备所需数据库。先看脚本顶部及 `--help`，确认输入和输出路径。

```bash
.venv/bin/python experiments/case_studies/replay_intro.py --help
.venv/bin/python experiments/case_studies/run_selected_cases.py --help
```

成功标志：帮助正常显示，不调用模型或数据库。

2. 真实回放入口需要读取本地Spider数据库，不发模型请求：

```bash
.venv/bin/python experiments/case_studies/replay_intro.py
```

成功标志：matched=true、network_requests=0。不要将其描述为当前模型重新完成Figure 1示意循环。

3. 重跑精选Spider案例，先查看计划：

```bash
.venv/bin/python experiments/case_studies/run_selected_cases.py \
  --datasets spider --output trajectories/case_studies/spider/new-run
```

成功标志：只打印命令，不写输入或调用模型。真实运行需事先配置PROVE_*端点并加 `--execute`，会产生推理费用；输出为自选新目录下的数据集/run，不自动采用comparison的完整矩阵布局，也不自动评分。该入口运行指定题号，不是全量pipeline。

4. 对新轨迹评分，Table VI的Spider系列用TS-SQL，BIRD用官方Gold；可以额外比较Chery-SQL。评分脚本不会调用模型，但会只读执行数据库SQL并写新评分目录。

```bash
.venv/bin/python experiments/shared/scoring.py \
  --dataset spider --cases trajectories/case_studies/spider/new-run/spider/run/cases.jsonl \
  --gold ts chery --output experiments/case_studies/scores/spider/new-run --execute
```

成功标志：各Gold目录生成summary.json、evaluation.jsonl、report.md，valid=true。再结合完整trace/model_log核对论文中的证据和SQL变化，不以程序执行完成代替案例正确。

其他脚本的完整参数、公开示例与SalesFlow数据边界见各文件开头。原生方言需提供对应只读服务连接；业务快照须由调用者提供，仓库不自动读取生产凭据或业务数据。
