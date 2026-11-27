# 从零运行 PROVE

所有操作在 PROVE 根目录执行。安装会创建独立环境；示例只写指定输出目录；真实修复会把问题、schema 和数据库样本发送到你配置的模型服务，可能产生费用。

1. 创建环境并安装：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
prove --help
```

成功标志：显示 `demo/run/prepare-data/check-data/evaluate` 命令。

2. 先运行无需账号的示例：

```bash
prove demo --output outputs/demo
```

成功标志：`status` 为 `verified`，输出 John、Brittany 的朋友数均为 0。模型响应是构造的离线记录，用来验证拒绝和再提案的循环，不代表模型准确率。

3. 根据 [数据说明](../data/README.md) 下载数据库。导入只复制，不修改下载源：

```bash
prove prepare-data --dataset spider --from /你的解压目录
prove check-data --dataset spider --deep
```

成功标志：`ready: true`。当前本机已准备了独立副本，公开仓库不包含这些大文件。

4. 配置自己的模型服务，然后先选少量任务：

```bash
export PROVE_BASE_URL=http://localhost:8000/v1
export PROVE_MODEL=你的服务模型名
export PROVE_API_KEY=你的密钥
prove run --dataset spider --limit 5 --output outputs/first-five
```

成功标志：`cases.jsonl` 中保存 5 条结果，`usage.json` 记录完成数和请求数。每条最多 6 次实际模型请求，重试也计入；默认关闭思考模式。密钥不能提交 Git。

5. 独立评分：

```bash
prove evaluate --cases outputs/first-five/cases.jsonl --gold evaluation/gold_sql/official_sql/spider.jsonl \
  --db-root data/spider/database --output outputs/first-five-score
```

成功标志：生成逐题评分、汇总和报告，并明确这是 5/1034 的局部评估。gold 不会进入修复阶段。

6. 运行离线检查与真实历史案例回放：

```bash
python -m pytest tests topline/tests -q
# Spider 数据库准备完成后再执行：
python scripts/replay_case.py
```

成功标志：无需数据库的测试通过；缺数据库的集成测试明确跳过。准备 Spider 后，qid885 显示 `matched: true`。历史 `temp_cover` 归档不包含在公开仓库中，不是使用前提。原生 MySQL/PostgreSQL 另按 [服务准备说明](native-databases.md) 操作。
