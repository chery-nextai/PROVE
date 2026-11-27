# 官方评估源码

本目录保存原样源码和来源清单，运行不依赖工作区中的其他仓库。

| 目录 | 上游与固定版本 | 实际使用 |
| --- | --- | --- |
| `spider/` | [taoyds/test-suite-sql-eval](https://github.com/taoyds/test-suite-sql-eval/tree/e97acc546ecbee8fa27fa8dbf025ef61493a876c)，Apache-2.0 | `exec_eval.py::eval_exec_match`及`parse.py`；从用户指定的本地官方checkout复制，已核对commit和上游文件内容 |
| `bird/` | [bird-bench/mini_dev](https://github.com/bird-bench/mini_dev/tree/abd11b6db92a1c9f809b32f7564c7c71b34d67f0) | `evaluation_ex.py::calculate_ex/execute_model`；从旧项目参考副本复制，两份EX源文件已在线逐字节核验；README保留上游许可和说明 |

每个目录的 `source.json` 记录SHA256与revision。`spider_metrics.py`只保留官方`evaluation.py`的难度函数和辅助函数（将方法提升为模块函数），使用官方dev.json的解析结构，不根据替代gold重新划分难度。该来源文件SHA256为 `7401e4014a8955376a7919c06903a7f0ab403c99e89f94204cd8f4c8e32ae779`。

## 适配边界

`evaluation/official.py`保留官方评分函数，隔离裸模块导入并注入数据库I/O：

- Spider保留官方预处理、DISTINCT移除、`order by`子串判断、列置换和多重集判等。关闭值填入；单库和多库使用显式冻结的库列表，不扫描未记录的邻接文件。两侧空结果仍按官方函数直接判等。
- BIRD按AST提取原文件中的两个评分函数执行，避免SQLite评估被顶层导入的MySQL/PostgreSQL客户端依赖牵连。官方`calculate_ex`和`execute_model`函数体不改写；以只读SQLite执行函数替代作者本机连接函数，预执行并缓存gold。EX按行集合比较，列序敏感，忽略行序与重复次数。
- 两者以只读immutable连接、SQLite授权器及VM进度回调执行查询，禁止写入；不使用修复执行器的sqlglot语法白名单。默认完整取结果，不截断。可显式启用行数保护，触发后标记未判定，不冒充错误预测。
- Spider默认每条SQL60秒；BIRD默认一对SQL30秒（扣除预执行gold耗时），保留官方func_timeout外层。只读保护、缓存和真实VM超时是执行适配，不声称逐字节运行上游原始数据库连接流程或复现VES计时。
- 预检查所有gold数据库，gold失败单列；预测执行失败、空预测计错，保留样本。空预测不进入上游Spider会越界的解析步骤。官方函数的预测预处理异常按预测错误处理。
- Spider沿用官方UTF-8 `errors=ignore`读取；BIRD沿用SQLite默认严格解码。测试库必须schema相容，缺少多库时拒绝多库模式，不静默降级。

上游源码保持原样；以上差异全部在适配层。测试包含与未注入I/O的官方函数逐对比较，以及排序、重复行、DISTINCT、空结果、超时与只读验证。
