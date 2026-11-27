# 原版 BGE-small-en 的离线 FP32 ONNX 重导出

这是官方 `BAAI/bge-small-en` revision `2275a7bdee235e9b4f01fa73aa60d3311983cfea` 的本地重导出，**不是原 FastEmbed GCS 压缩包**。文件名 `model_optimized.onnx` 仅满足 FastEmbed 0.3.6 缓存约定，不代表执行了优化或量化，也不声明与 GCS 文件字节一致。未替换为 v1.5。

源身份由仓库内 `bge-small-en-source.json` 固定：该清单来自官方 Hugging Face 指定 revision 的 tree API，含全部 13 个文件的大小及 Git blob SHA1 或 LFS SHA256。导出前逐项验证、拒绝额外或缺失文件及 symlink，目录名不能代替身份验证。manifest 的 source hash 递归覆盖 `1_Pooling/config.json` 等嵌套文件，并记录可信清单自身 SHA256。

模型加载只读取本地 `model.safetensors`，明确设置 `use_safetensors=True`、`local_files_only=True`、`trust_remote_code=False`，不反序列化 `pytorch_model.bin`。整个加载、导出、数值验证期间禁用 Python socket 连接。输出为 CPU FP32、BERT eager attention、opset 17、动态 batch/sequence 的 `last_hidden_state`。FastEmbed 使用第一 token（CLS）再 L2 归一化；不额外添加 query 前缀。

## 操作步骤

以下命令在 PROVE 目录运行。安装依赖会访问软件包仓库并修改指定隔离虚拟环境；导出会新增约 130 MB 模型及配置文件，拒绝覆盖任何已有输出目录。输入权重不会改动。

1. 安装固定依赖到独立环境：

   ```sh
   uv pip install --python topline/.cache/maple-venv/bin/python -r topline/methods/maple/requirements-export.txt
   ```

   成功标志：安装结束无错误；不使用系统 Python 环境。

2. 使用已校验的官方本地 snapshot 导出到全新缓存目录：

   ```sh
   topline/.cache/maple-venv/bin/python -m topline.methods.maple.export_onnx \
     --source topline/.cache/models/BAAI-bge-small-en/2275a7bdee235e9b4f01fa73aa60d3311983cfea \
     --output topline/.cache/fastembed-reexport/fast-bge-small-en
   ```

   成功标志：输出 JSON 中 `status` 为 `validated`，目录内出现 `export-manifest.json`。若目录已存在，选择另一个缓存父目录，仍保留目录末尾名称 `fast-bge-small-en`。失败目录可能保留用于诊断，没有 validated manifest 的目录不得用于正式检索。

3. FastEmbed 的 `cache_dir` 指向父目录 `topline/.cache/fastembed-reexport`。在检索前必须校验 manifest 和产物 hash；旧版 FastEmbed 的 GCS 分支并不以 `local_files_only=True` 作为完整脱网保证。只有精确且完整的 `fast-bge-small-en` 缓存目录才允许加载。

   成功标志：公共资源检查通过、没有联网回退。

## 核验内容

- 官方 PyTorch 输出对照 ONNX Runtime，raw `atol=1e-4, rtol=1e-4`；不调整阈值来掩盖失败。
- Hugging Face 与 FastEmbed 分词的 input IDs 和 attention mask 逐项一致。
- CLS 归一化对照 FastEmbed `embed`、`query_embed(list)` 和 `query_embed(str)` 的第一条结果，最大绝对误差不超过 `1e-5`，余弦不低于 `0.99999`。
- 保留 FastEmbed 0.3.6 的字符串双分支行为：`query_embed(str)` 的完整生成器会额外输出字符向量；Qdrant 只消费第一条，本工具不修补第三方实现。
- 空字符串、SQL 列名和值、日期数字、不同 batch/sequence、混合长短文本及截断到 512 token；全部样例的最近邻及完整相似度排序一致。
- manifest 记录每个样例的误差/余弦、官方目录所有文件 hash、产物 hash、导出脚本 hash、FastEmbed 关键源码 hash、依赖版本和阈值。输入目录中的 pickle 文件仅参与字节 hash，不会加载。

离线轻量测试：`python -m pytest topline/tests/test_maple_export.py`。真实模型数值核验由导出 CLI 内执行；成功 manifest 只在全部核验通过之后写入。本工具不构建向量索引、不调用 LLM。

加固版实际产物使用 `topline/.cache/fastembed-reexport-v2/fast-bge-small-en`，旧目录保留。
