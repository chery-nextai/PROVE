"""Explicit local resource configuration; no hidden service or model downloads."""
from pathlib import Path
import importlib.metadata
from prove.data import sha256


def local_identity(folder):
    """Hash regular resource files, excluding transient operating-system locks."""
    folder=Path(folder)
    if folder.is_symlink() or any(path.is_symlink() for path in folder.rglob('*')):
        raise ValueError('Resource symlinks are not supported; prepare regular local files')
    folder=folder.resolve()
    return {str(path.relative_to(folder)):sha256(path) for path in sorted(folder.rglob('*'))
            if path.is_file() and path.name not in {'.lock','lock','.DS_Store'} and not path.is_symlink()}


def maple_provider(root,dataset,options):
    if not options or set(options)-{'path','model_cache','embedding_model','setup_row_limit','setup_timeout'}:
        raise ValueError('Maple requires public resource options: path, model_cache, embedding_model')
    if not {'path','model_cache'} <= options.keys():
        raise ValueError('Maple resource indexes and model_cache are required before inference')
    path=(Path(root)/options['path']).resolve()
    cache=(Path(root)/options['model_cache']).resolve()
    if not path.is_dir() or not any(path.iterdir()) or not cache.is_dir() or not any(cache.iterdir()):
        raise ValueError('Maple resources unavailable; run its documented isolated setup before inference')
    model=options.get('embedding_model','BAAI/bge-small-en')
    if model!='BAAI/bge-small-en':
        raise ValueError('This pinned Maple adaptation requires BAAI/bge-small-en')
    from topline.methods.maple.embedding import inspect_cache
    embedding_identity=inspect_cache(cache)
    from topline.methods.maple.index_identity import bind_index
    index_identity=bind_index(path,cache)
    from topline.methods.maple import check_nlp_resources
    nlp_identity=check_nlp_resources()
    try:
        from qdrant_client import QdrantClient
    except ImportError:
        raise ValueError('Install isolated Maple requirements before inference') from None
    from topline.methods.maple.retrieval import QdrantRetrieval
    client=QdrantClient(path=str(path))
    try:
        from topline.methods.maple.embedding import set_local_model
        set_local_model(client,cache)
        provider=QdrantRetrieval(client,'SPIDER' if dataset=='spider' else 'BIRD',embedding_model=model)
        identity=dict(model=model,embedding=embedding_identity,index_provenance=index_identity,nlp=nlp_identity,model_files=local_identity(cache),
            index_files=local_identity(path),index_format='qdrant local regular files; excludes only lock/.DS_Store',
            dependency_versions={name:importlib.metadata.version(name) for name in ['qdrant-client','fastembed']})
    except Exception:
        client.close()
        raise
    return provider,client,identity
