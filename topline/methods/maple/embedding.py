"""Validate an explicitly prepared cache before FastEmbed can touch its GCS URL."""
import json
from pathlib import Path
from threading import Lock
from prove.data import sha256

MODEL='BAAI/bge-small-en'
REVISION='2275a7bdee235e9b4f01fa73aa60d3311983cfea'
REQUIRED=('model_optimized.onnx','config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json')
_BOUND={}
_LOCK=Lock()


def inspect_cache(cache):
    cache=Path(cache)
    folder=cache/'fast-bge-small-en'
    if cache.is_symlink() or any(p.is_symlink() for p in cache.rglob('*')):
        raise ValueError('Embedding cache symlinks are not supported')
    if any(not (folder/name).is_file() for name in REQUIRED):
        raise ValueError('Prepare the complete local fast-bge-small-en cache before setup or inference')
    manifest=folder/'export-manifest.json'
    if not manifest.is_file():
        raise ValueError('A validated embedding export manifest is required; no original GCS equivalence is assumed')
    record=json.loads(manifest.read_text())
    if record.get('status')!='validated' or record.get('artifact_kind')!='local_fp32_reexport_not_original_gcs':
        raise ValueError('Unvalidated embedding re-export')
    if record.get('source',{}).get('model')!=MODEL or record['source'].get('revision')!=REVISION:
        raise ValueError('Embedding export uses a different source model/revision')
    artifacts=record.get('artifacts',{})
    if not set(REQUIRED)<=artifacts.keys():
        raise ValueError('Embedding manifest lacks required file identities')
    for name,digest in artifacts.items():
        if Path(name).name!=name or not (folder/name).is_file() or sha256(folder/name)!=digest:
            raise ValueError('Embedding cache file differs from its validated export: '+name)
    return dict(model=MODEL,source_revision=REVISION,artifact_kind=record['artifact_kind'],
                export_manifest_sha256=sha256(manifest),validation=record['validation'])


def set_local_model(client,cache):
    """Reject Qdrant's process-global name-only cache instead of trusting its path."""
    identity=inspect_cache(cache)
    # Qdrant 1.11.1 ignores cache_dir if this model name was loaded previously.
    # A fresh CLI process is cheap and avoids mislabelling a preloaded object.
    signature=(str(Path(cache).resolve()),identity['export_manifest_sha256'])
    with _LOCK:
        existing=type(client).embedding_models.get(MODEL)
        bound=_BOUND.get(MODEL)
        if existing is not None and (bound is None or bound[0] is not existing or bound[1]!=signature):
            raise ValueError('Unbound or conflicting embedding already loaded; use a fresh process')
        client.set_model(MODEL,cache_dir=signature[0],threads=2,local_files_only=True)
        _BOUND[MODEL]=(type(client).embedding_models[MODEL],signature)
