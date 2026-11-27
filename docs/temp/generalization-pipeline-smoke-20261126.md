# 泛化 pipeline 真实冒烟验证（2026-11-26）

22个组合，每个组合前1题、只执行1次模型修复。实际模型：Qwen38-27B、Qwen3-14B、Qwen35-9B。全量实验尚未执行；单题结果不是论文准确率。

| 类别 | 数据集 | 实际模型 | 技术检查 | 状态 | 模型/DB调用 | 官方EX | Chery EX |
| --- | --- | --- | --- | --- | --- | --- | --- |
| datasets | spider-dk | Qwen38-27B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| datasets | spider-realistic | Qwen38-27B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| datasets | spider-syn | Qwen38-27B | 通过 | abstained | 3/2 | 1/1 | 1/1 |
| languages | cspider | Qwen38-27B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | spider | Qwen3-14B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | cspider | Qwen3-14B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | spider-dk | Qwen3-14B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | spider-realistic | Qwen3-14B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | spider-syn | Qwen3-14B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | bird-sqlite | Qwen3-14B | 通过 | abstained | 2/1 | 0/1 | 0/1 |
| model_scales | spider | Qwen35-9B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | cspider | Qwen35-9B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | spider-dk | Qwen35-9B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | spider-realistic | Qwen35-9B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | spider-syn | Qwen35-9B | 通过 | abstained | 2/1 | 1/1 | 1/1 |
| model_scales | bird-sqlite | Qwen35-9B | 通过 | abstained | 2/1 | 0/1 | 0/1 |
| sql_dialects | bird-mysql | Qwen38-27B | 通过 | abstained | 2/1 | 0/1 | 0/1 |
| sql_dialects | bird-postgresql | Qwen38-27B | 通过 | abstained | 2/1 | 0/1 | 0/1 |
| model_scales | bird-mysql | Qwen3-14B | 通过 | abstained | 2/1 | 0/1 | 0/1 |
| model_scales | bird-postgresql | Qwen3-14B | 通过 | abstained | 2/1 | 0/1 | 0/1 |
| model_scales | bird-mysql | Qwen35-9B | 通过 | abstained | 2/1 | 0/1 | 0/1 |
| model_scales | bird-postgresql | Qwen35-9B | 通过 | abstained | 2/1 | 0/1 | 0/1 |

134项回归测试通过；核对46份Gold评分manifest的输入哈希；每题trace和model_log均非空。两个原生数据库方言均通过修复前后与评分前后的指纹检查，未使用SQLite替代。输出检查未发现原生连接DSN或密码。COVER迁移来源文件哈希未变化。

首次原生预检发现 snapshot 模块引用不存在的 quote，6个组合在模型调用前失败。修复后仅续跑这6个组合；此前16个SQLite组合未重复推理。初始失败记录保存在 docs/provenance/generalization-native-initial-failure-20261126.json。

数据库和模型请求均已实际执行；没有请求模型进行额外重复试验。该冒烟题各模型均决定保留原候选（abstained），验证了数据准备、模型、数据库、轨迹和评分链路，不证明修复错误SQL的质量。

轨迹：trajectories/<dataset>/prove/<model>/2026-11-26/。评分：experiments/generalization/<group>/<dataset>/prove/<model>/2026-11-26/。Spider dev另含TS评分，其他数据集包含官方与Chery评分。

本地验证显式只读加载COVER已有私有环境与服务配置；开源入口无COVER默认路径依赖，使用者通过 --env-file、--mysql-connections、--postgresql-connections 显式提供配置。本轮临时连接映射只含环境变量名；DSN未写入仓库。

原生模块修复改变了实现指纹。修复之前产生的SQLite轨迹保留原实现哈希；不能在升级实现后将其冒充同版本续跑。需要新推理时使用新的日期目录。

运行步骤见 experiments/generalization/README.md。

评分目录已按类别迁移，22组结果不再存放在comparison；仅更新pipeline.json中的score_path，评分数据与轨迹内容未变。迁移校验记录：docs/provenance/generalization-score-relocation-20261126.json。
