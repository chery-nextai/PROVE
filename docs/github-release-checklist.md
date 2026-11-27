# GitHub 发布工作清单

检查日期：2026-11-27。目标组织为 `chery-nextai`，拟用仓库名 `PROVE`；尚未创建远程仓库、提交或推送。以下状态基于本地检查，不代表已公开发布。

## 1. 上传范围（已整理）

| 内容 | GitHub 策略 | 当前状态 |
| --- | --- | --- |
| `src/`、`experiments/`、`scripts/`、`tests/` | 上传源码、入口及说明 | 已整理；待首次提交 |
| `configs/`、`.env.example` | 上传无凭据配置和示例 | 保留；提交前复查 |
| `data/*/tasks.jsonl`、`data/manifests/`、`data/README.md` | 上传小型任务输入、下载地址与校验信息 | 共约1.43 MB，19个文件 |
| `evaluation/candidate_sql/`、`evaluation/gold_sql/` | 小型SQL输入及参考答案；需确认再分发条款 | 共约10.04 MB，40个文件；权限待确认 |
| `trajectories/spider_885/` | 上传公开案例的固定回放材料 | 保留 |
| 大数据库、MySQL/PostgreSQL seed | 不上传；提供官方地址、固定版本和SHA-256 | 已忽略；见数据说明 |
| 模型权重、向量索引、依赖环境 | 不上传；提供准备步骤和来源 | `.venv/`、`topline/.cache/` 已忽略 |
| `outputs/`、实验生成结果、运行轨迹 | 不上传日常产物 | 已忽略 |
| `temp_cover/` | 不上传本地历史核验资料 | 已忽略 |
| `docs/Salesflow/`、论文修订包及工作副本 | 不上传；保留本地 | Git与源码包均排除 |

统计来自当前非忽略文件：324个文件，无单文件超过5 MiB。数据目录本身不应整个删除：小型任务和清单是独立运行的必要输入。没有新建数据网盘或Release下载地址；现有链接来自发布者。

## 2. 数据下载（已提供，完整下载可达性待复核）

完整链接、版本和导入方法见 [数据说明](../data/README.md)，机器可读来源见 [sources.json](../data/manifests/sources.json)。

- Spider：[发布者页面](https://yale-lily.github.io/spider)、[数据库包](https://drive.google.com/file/d/1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J/view)。Drive可能受配额限制；必须匹配仓库清单，不声称最新版本。
- CSpider：[发布者页面](https://taolusi.github.io/CSpider-explorer/)、[数据包](https://drive.google.com/uc?id=1ecF1YUhbvFgN6lXzzIQeEwdiuhWj_o32)。
- Spider-Syn：[固定版本](https://codeload.github.com/ygan/Spider-Syn/zip/0b996a57b7e329c14c300a8fb13661da128a9ddc)；数据库按匹配的Spider版本准备。
- Spider-realistic：[发布记录](https://zenodo.org/records/5205322)；数据库按匹配的Spider版本准备。
- Spider-DK：[固定版本](https://codeload.github.com/ygan/Spider-DK/zip/5e16fa1f8cdbb401f3b55d2afb5a7c7435360590)；同时需要清单指定的Spider回退数据库。
- BIRD：[固定标注版本](https://huggingface.co/datasets/birdsql/bird_mini_dev/tree/5b256b5a9c17478f06ed6912612e9a14d17065c8)。数据库/seed来源为发布者链接的镜像层，脚本按 [bird.lock.json](../data/manifests/bird.lock.json) 下载并校验；不是把HF标注仓库误当数据库目录。

BIRD三种数据库来源：[SQLite](https://hub.docker.com/r/3036197201/bird-mini-dev-sqlite/tags)、[MySQL](https://hub.docker.com/r/3036197201/bird-mini-dev-mysql/tags)、[PostgreSQL](https://hub.docker.com/r/3036197201/bird-mini-dev-postgresql/tags)。使用下载脚本无需运行容器；原生服务仍须另行准备。以上链接是已有来源记录，本轮没有重新完整下载这些大文件。

## 3. 必须处理的发布决策

- [ ] **项目许可证**：按作者决定继续待办；当前 `LICENSE` 没有授予项目级开源许可。最终须选择许可证并同步元数据。
- [ ] **Maple源码再分发**：现有来源审计未找到明确许可。发布前取得许可或确定经过审查的外部获取方案；不能用PROVE许可证覆盖第三方源码。
- [ ] **数据与预测产物权限**：确认固定候选、官方/TS/Chery派生SQL的归属、署名和再分发条件，逐项更新第三方声明。
- [ ] **论文信息**：确认公开论文地址、作者名单、版本、引用格式，更新 `CITATION.cff` 和论文说明；当前不编造DOI。
- [ ] **论文与实现差异**：明确200行probe描述与20,000行执行上限/5行展示的关系；解释历史P50舍入差异。未解决前不声称逐项精确复现。

## 4. 技术验收

已完成：

- [x] 当前已准备数据库环境：142项测试通过。
- [x] 无数据库的公开文件副本：123项通过、19项集成测试明确跳过。
- [x] 测试依赖包含openpyxl；数据库集成测试具有明确marker和准备提示。
- [x] 源码包和wheel成功构建，未包含业务快照、论文过程副本、数据库、临时COVER资料。
- [x] wheel在临时目录导入自身源码，离线demo返回verified且零模型网络请求。
- [x] 快速入门不再要求不存在于发布仓库的temp_cover。

尚需：

- [ ] 在全新环境从零安装依赖，执行便携测试和demo。当前验证复用了本机依赖，不能冒充新环境验证。
- [ ] 检查Python支持范围：至少在拟正式支持的版本做验证，不将单一Python版本通过外推到全部版本。
- [ ] 复查下载链接与固定文件可获取性；如Spider配额阻断，明确报告并提供有权分发的匹配来源，不替换成不匹配数据库。
- [ ] 对最终提交集合再做一次敏感信息、符号链接、大文件检查，检查压缩包内部（若最终保留任何压缩包）。模式扫描不等于绝对无泄露。
- [ ] 如增加GitHub Actions，只跑便携测试和离线demo；不需要模型密钥，不下载大型数据库。数据库集成作为显式独立任务。
- [ ] 检查最终公开Markdown链接，保留上游README原文中的失效相对链接时注明它们属于上游文档。

## 5. GitHub 发布步骤（尚未执行）

1. 完成上述许可和发布范围决策，确认拟公开的文件集合。成功标志：没有未处理的发布阻断项。
2. 检查 `chery-nextai` 组织写入权限，确认 `PROVE` 仓库名及可见性；先读取远程状态避免覆盖已有仓库。成功标志：目标明确且无名称/权限冲突。
3. 审阅并暂存允许的文件，查看暂存差异与体积，再创建首次提交。成功标志：暂存集合不包含数据库、密钥、业务资料、缓存或运行结果。
4. 关联目标remote并推送；这会向外部账号写入并公开所选内容，执行前必须确认最终集合已验收。成功标志：GitHub首页显示README和预期目录。
5. 从GitHub重新clone到临时目录，按README安装、运行便携测试及离线demo，检查数据下载说明。成功标志：不依赖原PROVE/COVER路径即可通过。
6. 完成仓库描述、主题、引用信息；发布版本标签与Release时写明复现边界和已知限制。成功标志：用户可明确区分技术冒烟、历史回放与全量论文实验。

没有执行GitHub创建、提交、推送或模型推理。项目许可证待办是作者此前明确保留的决定，本清单不代为选择。
