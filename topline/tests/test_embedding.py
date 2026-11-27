import json
import pytest
from prove.data import sha256
from topline.methods.maple.embedding import inspect_cache,REQUIRED,MODEL,REVISION


def fixture_cache(tmp_path):
    folder=tmp_path/'fast-bge-small-en';folder.mkdir()
    for name in REQUIRED:(folder/name).write_bytes(b'fixture')
    record=dict(status='validated',artifact_kind='local_fp32_reexport_not_original_gcs',
        source=dict(model=MODEL,revision=REVISION),artifacts={name:sha256(folder/name) for name in REQUIRED},validation={})
    (folder/'export-manifest.json').write_text(json.dumps(record))
    return folder


def test_export_cache_identity_and_drift(tmp_path):
    folder=fixture_cache(tmp_path)
    assert inspect_cache(tmp_path)['source_revision']==REVISION
    (folder/'model_optimized.onnx').write_bytes(b'changed')
    with pytest.raises(ValueError,match='differs'):inspect_cache(tmp_path)


def test_cache_requires_full_validated_layout(tmp_path):
    with pytest.raises(ValueError,match='complete local'):inspect_cache(tmp_path)
    folder=fixture_cache(tmp_path)
    (folder/'export-manifest.json').unlink()
    with pytest.raises(ValueError,match='manifest'):inspect_cache(tmp_path)


def test_cache_rejects_symlink(tmp_path):
    folder=fixture_cache(tmp_path)
    (folder/'link').symlink_to(folder/'config.json')
    with pytest.raises(ValueError,match='symlinks'):inspect_cache(tmp_path)


def test_qdrant_global_cache_cannot_override_bound_path(tmp_path,monkeypatch):
    from topline.methods.maple import embedding
    fixture_cache(tmp_path)
    monkeypatch.setattr(embedding,'_BOUND',{})
    class Client:
        embedding_models={MODEL:object()}
        def set_model(self,*args,**kwargs):self.embedding_models.setdefault(MODEL,object())
    client=Client()
    with pytest.raises(ValueError,match='Unbound'):embedding.set_local_model(client,tmp_path)
    client.embedding_models.clear()
    embedding.set_local_model(client,tmp_path)
    embedding.set_local_model(client,tmp_path)
    client.embedding_models[MODEL]=object()
    with pytest.raises(ValueError,match='Unbound'):embedding.set_local_model(client,tmp_path)


def test_index_refuses_unbound_existing_vectors(tmp_path,monkeypatch):
    from topline.methods.maple import index_identity
    monkeypatch.setattr(index_identity,'expected',lambda cache:{'model':'fixture'})
    index=tmp_path/'index';index.mkdir();(index/'storage.sqlite').write_text('old vectors')
    with pytest.raises(ValueError,match='no embedding provenance'):index_identity.bind_index(index,tmp_path,create=True)
    fresh=tmp_path/'new-index'
    index_identity.bind_index(fresh,tmp_path,create=True)
    index_identity.bind_index(fresh,tmp_path)
    monkeypatch.setattr(index_identity,'expected',lambda cache:{'model':'changed'})
    with pytest.raises(ValueError,match='identity changed'):index_identity.bind_index(fresh,tmp_path)


def test_failed_mining_query_is_not_silently_skipped(tmp_path):
    import sqlite3
    from prove.database import Database
    from topline.methods.maple.support import setup_connection,SetupUnavailable
    path=tmp_path/'fixture.sqlite'
    sqlite3.connect(path).close()
    db=Database(path)
    with pytest.raises(SetupUnavailable,match='incomplete schema mining'):
        with setup_connection(db) as con:con.execute('SELECT * FROM missing_table')
    assert db.maple_setup_log[-1]['status']=='failed'


def test_maple_budget_and_no_output_are_not_technical_passes():
    from topline.analysis import run_health
    for status in ['model_budget_exhausted','no_executable_output']:
        row=dict(qid=1,status=status,candidate_sql='SELECT 1',final_sql='SELECT 1')
        assert not run_health([row])['technical_smoke_pass']


def test_suite_dataset_specific_indexes():
    from topline.suite import method_options
    options={'maple':{'spider':{'path':'spider'},'bird-sqlite':{'path':'bird'}}}
    assert method_options(options,'maple','bird-sqlite')=={'path':'bird'}
    with pytest.raises(ValueError,match='both datasets'):
        method_options({'maple':{'spider':{}}},'maple','spider')
