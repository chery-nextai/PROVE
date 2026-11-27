# PROVE 自动化测试

`tests/` 只验证代码行为和论文实验入口的技术冒烟，不保存论文结果，也不默认调用真实模型服务。实验入口本身位于 [`experiments/`](../experiments/)；真实模型冒烟使用对应 pipeline 的默认少量题模式与 `--execute`（参数以各入口帮助为准），测试则使用离线回放或本地替身，避免费用和网络依赖。

## 目录

| 目录 | 内容 |
| --- | --- |
| `core/` | PROVE 提案、探针、审查、拒绝、预算与序列化 |
| `runtime/` | 断点续跑、输入隔离、轨迹开关、失败保存 |
| `data/` | Chery-SQL 工作簿导出和安全校验 |
| `experiments/comparison/` | Spider/BIRD 主流程；对比方法 pipeline 当前以 EFR 验证串联 |
| `experiments/generalization/` | 数据集、语言、SQL 方言和模型规模 pipeline |
| `experiments/ablation/` | 消融矩阵和组件替换策略 |
| `experiments/efficiency/` | 预算、交互、资源统计及矩阵隔离 |
| `parity/` | 历史 qid885 和 COVER 迁移回放一致性 |
| `helpers.py` | 离线 HTTP 响应替身；禁止网络回退 |

## 验证边界

- 模型响应来自离线回放或模拟；通过测试不能证明真实模型服务可用或论文准确率已复现。
- SQLite 流程包含本地数据库执行与实际评分；原生 MySQL 方言测试主要验证参数传递与隐私映射，不连接原生服务。
- MapleDoctor、PV-SQL、Self-Refine 的方法测试另见 `topline/tests/`；此处 EFR pipeline 测试不能替代其他方法的真实运行验证。
- 历史请求指纹和矩阵一致性只覆盖已保存的回放与配置，不能替代论文全部任务的全量复现。

## 运行

```bash
.venv/bin/python -m pytest tests -q
```

成功标志：所有测试通过。标注 `integration` 的数据库集成测试在缺数据库时给出准备命令并跳过；跳过不等于全量实验已完成。

需要测试某个类别时，例如：

```bash
.venv/bin/python -m pytest tests/experiments/comparison -q
.venv/bin/python -m pytest tests/parity -q
```

测试输出写入 pytest 临时目录。正式轨迹和评分由 `experiments` pipeline 写入 `trajectories/` 与 `experiments/...`，不会写入本目录。

包含对照方法实现的完整本地测试：

```bash
.venv/bin/python -m pytest tests topline/tests -q
```

## 无数据与有数据的两层验证

```bash
# 首次下载即可运行，不需要大数据库或模型账号
.venv/bin/python -m pytest tests topline/tests -m "not integration" -q
# 按 data/README.md 准备相应数据库后运行
.venv/bin/python -m pytest tests -m integration -q -rs
```

成功标志：便携测试全部通过；集成测试须查看跳过原因。缺数据库的跳过不能当作数据库验证通过。默认完整命令会执行已具备数据库的集成测试，并明确跳过缺少数据的部分。
