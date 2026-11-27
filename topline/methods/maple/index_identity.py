"""Bind a dedicated local index to its embedding model before any vectors exist."""
import importlib.metadata
import json
from pathlib import Path
from prove.data import sha256
from prove.runtime.storage import write_json
from .embedding import inspect_cache

NAME='maple-index-provenance.json'


def expected(cache):
    identity=inspect_cache(cache)
    return dict(embedding_model=identity['model'],source_revision=identity['source_revision'],
        artifact_kind=identity['artifact_kind'],export_manifest_sha256=identity['export_manifest_sha256'],
        dependencies={n:importlib.metadata.version(n) for n in ['qdrant-client','fastembed','onnxruntime','tokenizers']})


def bind_index(index,cache,*,create=False):
    index=Path(index)
    if index.is_symlink() or any(p.is_symlink() for p in index.rglob('*')):
        raise ValueError('Index symlinks are not supported')
    path=index/NAME
    target=expected(cache)
    if path.exists():
        if json.loads(path.read_text())!=target:raise ValueError('Index embedding identity changed')
    elif create:
        if index.exists() and any(index.iterdir()):
            raise ValueError('Existing nonempty index has no embedding provenance; use a new directory')
        index.mkdir(parents=True,exist_ok=True)
        write_json(path,target)
    else:raise ValueError('Index lacks embedding provenance; prepare it before inference')
    return dict(**target,provenance_sha256=sha256(path))


def bind_database(index,dataset,db_id,db,*,create=False):
    from prove.data import valid_id
    valid_id(db_id)
    if dataset not in {'spider','bird-sqlite'}:raise ValueError('Invalid index dataset')
    identity=dict(dataset=dataset,db_id=db_id,database_sha256=sha256(db.path),
        mining_sha256=sha256(Path(__file__).with_name('support.py')),
        setup_row_limit=getattr(db,'maple_setup_row_limit',100000),
        setup_timeout=getattr(db,'maple_setup_timeout',30))
    path=Path(index)/'maple-databases'/(dataset+'-'+db_id+'.json')
    if path.exists():
        if json.loads(path.read_text())!=identity:raise ValueError('Index database/mining identity changed: '+db_id)
    elif create:
        path.parent.mkdir(parents=True,exist_ok=True);write_json(path,identity)
    else:raise ValueError('Index database preparation identity missing: '+db_id)
    return identity
