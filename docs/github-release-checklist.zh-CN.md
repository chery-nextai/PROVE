# PROVE GitHub 发布工作清单

核对日期：2026-11-27。目标组织：`chery-nextai`；拟用仓库名：`PROVE`。该远端仓库名称尚未在线核验。当前本地分支为 `prepare/prove-release`，尚无提交和 remote。本清单不代表已上传或已公开。

## 1. 上传与下载边界

大数据库、原生 seed、向量索引和模型权重不上传 Git。发布下载说明、固定版本、SHA-256 清单和准备命令。文件保留在本机，不删除。

| 内容 | GitHub 处理 |
| --- | --- |
| `data/*/tasks.jsonl` | 保留：八个数据集的标准化任务输入，单文件约67–266 KB |
| `data/manifests/`、`data/README.md` | 保留：版本、来源、下载入口、哈希和导入说明 |
| `data/*/database/`、SQLite 文件、`*.sql.gz` | 排除：用户按官方来源下载并校验 |
| `evaluation/candidate_sql/` | 拟保留：小型冻结预测、来源和许可；再分发范围仍须确认 |
| `evaluation/gold_sql/` | 拟保留：官方、TS、Chery 参考 SQL；保留来源与裁决状态，确认适用条款 |
| Maple 模型缓存和索引 | 排除：按 `topline/methods/maple/` 文档准备 |
| 运行轨迹与评分目录 | 排除：仅保留精选 qid885 回放 fixture 和生成说明 |
| `docs/Salesflow/`、论文工作副本、`temp_cover/` | 排除：本地保留，不随仓库或源码包发布 |

当前未忽略发布候选：324个文件，无超过5 MiB的单文件。`data` 发布内容19个文件、1,429,433字节（约1.43 MB）；`evaluation` 约10.04 MB。上述数字是本次清单写入前快照，不是后续提交的固定文件数。

## 2. 大数据下载入口

完整版本与限制见 [数据说明](../data/README.md) 和 [来源登记](../data/manifests/sources.json)。以下是登记的发布者入口，本次未重新联网或下载验证，不承诺所有大文件当前均可获取。

| 数据 | 下载入口及注意事项 |
| --- | --- |
| Spider | [发布者](https://yale-lily.github.io/spider)、[登记的数据库下载](https://drive.google.com/file/d/1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J/view)；Drive可能限流，以清单哈希为准 |
| CSpider | [发布者](https://taolusi.github.io/CSpider-explorer/)、[登记的完整包](https://drive.google.com/uc?id=1ecF1YUhbvFgN6lXzzIQeEwdiuhWj_o32) |
| Spider-Syn | [固定版本](https://codeload.github.com/ygan/Spider-Syn/zip/0b996a57b7e329c14c300a8fb13661da128a9ddc)，配合匹配的Spider数据库 |
| Spider-realistic | [发布者数据页](https://zenodo.org/records/5205322)，配合匹配的Spider数据库 |
| Spider-DK | [固定版本](https://codeload.github.com/ygan/Spider-DK/zip/5e16fa1f8cdbb401f3b55d2afb5a7c7435360590)，需DK覆盖库和清单要求的Spider回退库 |
| BIRD注释 | [固定Hugging Face版本](https://huggingface.co/datasets/birdsql/bird_mini_dev/tree/5b256b5a9c17478f06ed6912612e9a14d17065c8)，不是全部数据库本体 |
| BIRD SQLite | [发布者链接的数据库镜像](https://hub.docker.com/r/3036197201/bird-mini-dev-sqlite/tags) |
| BIRD MySQL | [发布者链接的seed镜像](https://hub.docker.com/r/3036197201/bird-mini-dev-mysql/tags) |
| BIRD PostgreSQL | [发布者链接的seed镜像](https://hub.docker.com/r/3036197201/bird-mini-dev-postgresql/tags) |

BIRD使用 `scripts/download_bird_databases.py` 按 `data/manifests/bird.lock.json` 固定摘要提取文件；不依赖标签最新内容，也不启动容器。下载成功不等于原生数据库服务已部署。数据库须经 `prove check-data --dataset <dataset> --deep` 校验后使用。

## 3. 已完成的发布准备

- [x] 按核心源码、数据、评估、论文实验、轨迹和测试划分目录。
- [x] 论文对比、泛化、消融、效率实验采用分类pipeline；默认小规模，显式全量。
- [x] 大数据库、缓存、运行结果、本地业务快照和论文工作副本同时从Git/源码包范围排除。
- [x] 快速入门不再依赖未发布的 `temp_cover`。
- [x] 测试依赖包含openpyxl，数据库测试标注integration并明确缺数据时的跳过原因。
- [x] 本机准备好数据时142项通过；无数据库发布副本123项通过、19项跳过。
- [x] sdist/wheel构建和包内容检查通过；解压wheel在临时目录运行离线demo成功。

## 4. 公开前需要解决的事项

### 权利与发布范围

- [ ] 项目许可证：用户暂缓决定，继续保留待办；当前LICENSE不授予项目级开源许可，不能将待定声明当作开源许可证。
- [ ] MapleDoctor派生源码：确认上游再分发许可；若不能确认，制定外部获取与本地适配方案，再测试该方案。不自动删除方法、不擅自套用项目许可证。
- [ ] 冻结预测和Gold：逐项记录可再分发依据、署名与许可证保留要求；未确认的材料不能仅因体积小就认定可公开。
- [ ] Chery-SQL：确认发布范围；保留真实裁决状态，不把官方回退说成人工修正。
- [ ] 论文/CITATION：确认作者、标题、版本、论文公开地址；未确认的DOI、年份或下载地址不编造。

### 首次使用与可复现性

- [ ] 新建隔离依赖环境，严格按README安装 `.[test]`；目前发布副本测试仍复用本机依赖。
- [ ] 独立环境验证 `prove --help`、离线demo、便携测试、评分适配器和源码包安装。
- [ ] 复查发布者大数据入口可达性，至少验证下载命令和固定版本的对应关系；无法访问的链接记录限制，不静默换版本。
- [ ] 在公开文档中解决或明确论文probe行数与实现限制的区别、历史P50取舍；不得通过改历史结果掩盖差异。
- [ ] 明确哪些实验只是技术冒烟、哪些有全量结果；失败与跳过均如实报告。

### 自动化与最终检查

- [ ] 添加轻量GitHub Actions：无需模型账号和大数据库，运行便携测试与构建；真实服务测试保持显式执行。
- [ ] CI选择经过验证的Python版本；不把单一本机Python3.14测试当作所有Python>=3.11均已验证。
- [ ] 对最终拟提交清单重新做敏感信息扫描：密钥、私有连接、业务材料、个人绝对路径和归档内容。
- [ ] 检查Git与sdist清单的一致性、无大文件、无意外符号链接，检查README本地链接与命令。
- [ ] 复查所有历史provenance按日期解读，不把旧通过记录当作本次认证。

## 5. GitHub 上传步骤与成功标志

以下是实际上传前后仍需执行的工作，不代表已执行。Git提交和推送会永久记录所选内容，公开仓库的内容可能被第三方复制；必须先核对具体待提交文件。

1. 确认目标 `chery-nextai/PROVE` 的现状和账户权限，不覆盖已有仓库。
   成功标志：明确仓库是否存在、当前可见性、写入权限及保护规则。
2. 在清洁临时发布副本完成最终测试、包检查和扫描。
   成功标志：保存可核对的验证结果，列出仍未解决的发布事项。
3. 审查 `git add --dry-run` 与文件清单，再暂存允许发布的文件。
   成功标志：暂存区不含大数据库、缓存、业务资料、私有配置或许可未解决的材料。
4. 检查暂存diff并创建首个提交；设置正确作者信息，不伪造身份。
   成功标志：提交包含预期文件，提交后源码工作区状态可解释。
5. 配置已确认的remote和分支；若需创建仓库，确认可见性后操作。
   成功标志：remote准确，不覆盖远端已有历史。
6. 在授权公开范围与未决项处理完成后推送；仓库描述、主题和主页使用已确认信息。
   成功标志：GitHub文件页和README正确，数据库目录不可见，CI通过。
7. 从GitHub重新克隆到独立目录，按README完成便携测试与demo。
   成功标志：首次读者无需本机路径或COVER即可完成；数据准备后再运行数据库集成测试。
8. 完成最终元数据后再决定标签/Release，不能用Release宣称尚未完成的全量复现。
   成功标志：标签、代码、论文版本与复现范围一致。

项目许可证待定不会阻止本地整理和验证，但在选择许可证前，该仓库不能被描述为已经获得项目级开放授权。上传公开前仍需解决第三方再分发范围。具体发布状态见 [verification.md](verification.md)。
