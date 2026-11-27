# PROVE 辅助工具

这里仅保留可复用的准备、检查、导出和案例回放工具。论文实验的主入口位于 `experiments/`，共享执行与评分模块位于 `experiments/shared/`。

| 工具 | 用途 | 是否调用模型 |
| --- | --- | --- |
| `check_benchmarks.py` | 检查八个数据集的冻结输入、数据库文件和 Gold 对齐 | 否 |
| `download_bird_databases.py` | 下载并校验固定版本的 BIRD 数据库层 | 否 |
| `export_chery.py` | 根据人审工作簿导出 Chery-SQL | 否 |
| `replay_case.py` | 回放 Figure 1 的历史 qid885 响应 | 否；使用保存的响应 |

常用命令：

```bash
.venv/bin/python scripts/check_benchmarks.py
.venv/bin/python scripts/check_benchmarks.py --deep
.venv/bin/python scripts/download_bird_databases.py --help
.venv/bin/python scripts/export_chery.py --help
.venv/bin/python scripts/replay_case.py --help
```

成功标志由各脚本的帮助和文件顶部说明给出。下载工具会写入数据目录；导出工具需要人工审核工作簿；回放工具需要本地案例数据库。真实修复、评分、泛化、消融和效率实验不要从这里启动，应使用对应的 pipeline。

## 历史迁移脚本

Chery-SQL 的一次性整合、历史重评分、旧审计报告和归档一致性验证已移到 `temp_cover/legacy_scripts/`。这些脚本依赖当时的 COVER 快照、日期目录或历史输出，默认不属于 PROVE 运行时，也不应作为当前论文结果入口。归档说明见 `temp_cover/README.md`。
