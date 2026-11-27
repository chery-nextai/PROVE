# Offline FP32 embedding export

Export official [BAAI/bge-small-en](https://huggingface.co/BAAI/bge-small-en) revision `2275a7bdee235e9b4f01fa73aa60d3311983cfea`, not v1.5. This is a local re-export, not byte-identical recovery of the unavailable FastEmbed GCS archive. `model_optimized.onnx` is the FastEmbed 0.3.6 cache filename; it does not imply optimization or quantization.

The pinned `bge-small-en-source.json` identifies all 13 source files by size and Git blob SHA1 or LFS SHA256. Export rejects missing, extra or symlinked files, including nested configuration mismatches. Loading uses local safetensors with `local_files_only=True` and `trust_remote_code=False`; pickle files are hashed but never loaded. Python socket connections are disabled during loading, export and validation.

## Export

Run from the repository root. Installation downloads dependencies into an isolated environment. Export writes approximately 130 MB and refuses an existing output directory; source weights remain unchanged.

1. Create a compatible isolated environment, then install the pinned export dependencies:

   ```bash
   uv venv --python 3.12 topline/.cache/maple-venv
   uv pip install --python topline/.cache/maple-venv/bin/python -r topline/methods/maple/requirements-export.txt
   ```

   Success: installation completes in that environment.

2. Download the complete pinned official snapshot to the source path, then export:

   ```bash
   topline/.cache/maple-venv/bin/python -m topline.methods.maple.export_onnx \
     --source topline/.cache/models/BAAI-bge-small-en/2275a7bdee235e9b4f01fa73aa60d3311983cfea \
     --output topline/.cache/fastembed-reexport/fast-bge-small-en
   ```

   Success: JSON reports `status: validated` and writes `export-manifest.json`. For another attempt, use a new parent directory while retaining the basename `fast-bge-small-en`. Failed outputs are diagnostic artifacts, not qualified resources.

3. Set the resource `model_cache` to the parent directory `topline/.cache/fastembed-reexport`. Runtime validates the manifest and artifact hashes before retrieval. Success: resource preflight passes without network fallback. FastEmbed's legacy GCS loader alone does not provide an offline guarantee.

## Validation contract

The exporter uses CPU FP32, BERT eager attention, opset 17, dynamic batch/sequence and `last_hidden_state`. Embeddings use the first token (CLS) plus L2 normalization, without an added query prefix.

- PyTorch versus ONNX Runtime: raw `atol=1e-4`, `rtol=1e-4`.
- Hugging Face versus FastEmbed: identical input IDs and attention masks.
- Normalized CLS versus FastEmbed: maximum absolute error at most `1e-5`, cosine at least `0.99999`.
- Fixed examples cover empty strings, SQL names/values, dates, variable batches/sequences and 512-token truncation; nearest-neighbor and complete similarity rankings must match.
- FastEmbed 0.3.6 `query_embed(str)` yields additional character embeddings; validation compares the first result consumed by Qdrant and preserves that upstream behavior.

The manifest records source/artifact/script hashes, dependency identities, thresholds and per-example evidence. It is written only after all checks pass. Passing fixed examples does not prove equivalence for every input or equivalence to the GCS bytes.

```bash
python -m pytest topline/tests/test_maple_export.py -q
```

These lightweight tests do not replace numerical export validation. Export does not construct vector indexes or call an LLM.
