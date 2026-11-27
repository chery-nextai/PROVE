# 运行配置

- `repair_settings.json`：PROVE 修复的预算、超时、并发、模型请求选项和轨迹保存模式。原名为 `default.json`。
- `benchmarks/<dataset>.json`：题目、候选 SQL、数据库和评分参考的路径；通过 `--dataset` 选择。
- `models/endpoint_profiles.json`：泛化 pipeline 的27B／14B／9B端点环境变量映射和模型身份校验，不保存凭据。`models/14b.json`、`27b.json`、`9b.json` 是模型别名说明，不自动切换端点，也不能作为 `--settings` 文件。实际端点、模型和凭据通过 `PROVE_BASE_URL`、`PROVE_MODEL`、`PROVE_API_KEY` 设置。
- `experiments/baseline_resources.json`：MapleDoctor 检索库、嵌入模型缓存和资源准备参数，由对照 pipeline 的 `--options` 读取。
- `experiments/exploratory_qids.json`：论文预算与参数交互实验选定题号及原始来源哈希，由实验扫描脚本读取。
- `connections.example.json`：BIRD 原生数据库标识到连接环境变量名的映射示例，不含连接密码。

在仓库根目录、准备好数据库和模型端点后使用：

```bash
prove run --dataset spider --settings configs/repair_settings.json --output outputs/spider-new-run
```

该命令会调用模型、消耗额度，并写入新结果目录。完整运行的成功标志为 `usage.json` 中 `completed == expected`、`stopped: false`；这不代表每题修复正确。

`ppc_k`、`evaluation_row_limit` 两个无实际作用的历史字段已从当前配置与调用接口删除。独立评分的读取上限通过 `prove evaluate --row-limit <行数>` 设置，默认 100000。

历史运行目录中的 settings、manifest、启动脚本及来源哈希保留当时原样，不随配置改名重写。复跑历史命令时，应使用新配置路径，并从旧自定义 settings 中删除这两个字段；这不会改变它们原先未参与计算的事实。新旧代码与配置身份不同，不能在旧运行目录直接续跑，应使用新输出目录。

配置统一存放在本目录；原 `experiments/configs/` 已移除。实验矩阵校验记录位于 `docs/provenance/experiment_matrix_identity.json`，用于检查与 COVER 原始配置和提交顺序的一致性，不是运行参数。历史运行中冻结的配置和路径记录不重写。

运行前可在PROVE根目录执行 `.venv/bin/python scripts/check_benchmarks.py`，批量检查八数据集输入、数据库文件和Gold对齐；加 `--deep` 检查数据库文件哈希。该工具只读本地文件，不调用模型或原生数据库服务。
