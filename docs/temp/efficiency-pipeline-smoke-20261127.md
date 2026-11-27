# 效率pipeline真实冒烟（2026-11-27）

模型Qwen38-27B；默认技术冒烟，每组合或矩阵实例只运行1次。没有执行完整1200/5880矩阵，也没有生成论文曲线。

| 入口 | 范围 | 结果 |
| --- | --- | --- |
| pipeline_resources.py | Spider/BIRD SQLite × PROVE/EFR，各1题 | Spider两组通过；BIRD两组模型传输错误；均保留评分、资源统计和轨迹 |
| pipeline_budget.py | 原矩阵顺序每数据集首个实例，共2个 | 两组均通过，自动完成Gold评分 |
| pipeline_interactions.py | 原矩阵顺序每数据集首个实例，共2个 | 两组均通过，自动完成Gold评分 |

142项回归测试通过；20份Gold评分manifest输入哈希一致；资源统计源哈希与cases一致。三个入口help和计划模式通过，COVER来源文件哈希未变。

资源评分位于experiments/efficiency/resources/<dataset>/<method>/<model>/<date>/；矩阵评分位于experiments/efficiency/<budget或interactions>/<model>/<date>/，内部按数据集/配置分类。轨迹位于trajectories/efficiency/对应类别。执行步骤与--full含义见experiments/efficiency/README.md及脚本顶部。

首次资源统计因argv未传入解析器而停止；修复后用--resume复用已完成Spider PROVE记录，没有重复推理。统计兼容缺失tokens；known_tokens仅已知部分，需结合usage_missing_calls，不是完整HTTP请求账本。
