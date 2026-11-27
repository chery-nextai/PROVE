"""Small offline checks; no model weights, network, or heavy imports required."""
import importlib.util
import json
from pathlib import Path
import socket

import pytest

_spec = importlib.util.spec_from_file_location('maple_export_standalone', Path(__file__).parents[1] / 'methods/maple/export_onnx.py')
exporter = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(exporter)


def source_fixture(tmp_path, monkeypatch):
    source = tmp_path / exporter.REVISION
    source.mkdir()
    for name in (*exporter.FILES, 'model.safetensors'):
        (source / name).write_text('{}')
    (source / 'config.json').write_text(json.dumps({'model_type':'bert','hidden_size':384}))
    pinned = tmp_path / 'test-only-source-manifest.json'
    pinned.write_text(json.dumps({'model':'BAAI/bge-small-en','revision':exporter.REVISION,
        'files':{p.name:{'size':p.stat().st_size,'algorithm':'sha256','digest':exporter.sha256(p)}
                 for p in source.iterdir()}}))
    monkeypatch.setattr(exporter, 'SOURCE_MANIFEST', pinned)
    return source


def test_offline_guard_restores_network_functions():
    before = socket.create_connection
    with exporter.no_network():
        with pytest.raises(RuntimeError, match='Network forbidden'):
            socket.create_connection(('127.0.0.1', 1))
        with socket.socket() as sock:
            with pytest.raises(RuntimeError, match='Network forbidden'):
                sock.connect(('127.0.0.1', 1))
    assert socket.create_connection is before


def test_source_requires_pinned_revision_and_safetensors(tmp_path, monkeypatch):
    source = source_fixture(tmp_path, monkeypatch)
    assert exporter.require_source(source) == source.resolve()
    (source / 'model.safetensors').unlink()
    (source / 'pytorch_model.bin').write_text('never load this pickle')
    with pytest.raises(ValueError, match='model.safetensors'):
        exporter.require_source(source)
    with pytest.raises(ValueError, match='pinned snapshot'):
        exporter.require_source(tmp_path)


def test_existing_output_rejected_before_heavy_imports(tmp_path, monkeypatch):
    source = source_fixture(tmp_path, monkeypatch)
    output = tmp_path / 'fast-bge-small-en'
    output.mkdir()
    sentinel = output / 'keep'
    sentinel.write_bytes(b'original')
    with pytest.raises(FileExistsError, match='overwrite'):
        exporter.export(source, output)
    assert sentinel.read_bytes() == b'original'


def test_source_config_and_hash(tmp_path, monkeypatch):
    source = source_fixture(tmp_path, monkeypatch)
    (source / 'config.json').write_text('{"model_type":"bert", "hidden_size":768}')
    with pytest.raises(ValueError, match='Source (size|hash) mismatch'):
        exporter.require_source(source)
    p = tmp_path / 'a'
    p.write_bytes(b'abc')
    assert exporter.sha256(p) == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'


def test_renamed_fake_weights_cannot_claim_official_revision(tmp_path):
    source = tmp_path / exporter.REVISION
    source.mkdir()
    pinned = json.loads(exporter.SOURCE_MANIFEST.read_text())
    assert len(pinned['files']) == 13
    for name in pinned['files']:
        p = source / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'fake model')
    with pytest.raises(ValueError, match='Source (size|hash) mismatch'):
        exporter.require_source(source)


def test_same_size_drift_and_symlink_rejected(tmp_path, monkeypatch):
    source = source_fixture(tmp_path, monkeypatch)
    p = source / 'model.safetensors'
    p.write_bytes(b'[]')  # same size as fixture {}, so only hash detects it
    with pytest.raises(ValueError, match='Source hash mismatch: model.safetensors'):
        exporter.require_source(source)
    p.unlink()
    p.symlink_to(source / 'tokenizer.json')
    with pytest.raises(ValueError, match='symlinks'):
        exporter.require_source(source)


def test_nested_pooling_config_in_recursive_hashes(tmp_path, monkeypatch):
    source = source_fixture(tmp_path, monkeypatch)
    nested = source / '1_Pooling' / 'config.json'
    nested.parent.mkdir()
    nested.write_text('{"pooling_mode_cls_token":true}')
    hashes = exporter.source_hashes(source)
    assert hashes['1_Pooling/config.json'] == exporter.sha256(nested)
    # An unpinned nested file must also fail identity validation.
    with pytest.raises(ValueError, match='Source file set differs'):
        exporter.require_source(source)
    pinned = json.loads(exporter.SOURCE_MANIFEST.read_text())
    pinned['files']['1_Pooling/config.json'] = {
        'size':nested.stat().st_size, 'algorithm':'sha256', 'digest':exporter.sha256(nested)}
    exporter.SOURCE_MANIFEST.write_text(json.dumps(pinned))
    assert exporter.require_source(source) == source.resolve()
    nested.write_text('{"pooling_mode_cls_token":null}')
    with pytest.raises(ValueError, match='Source hash mismatch: 1_Pooling/config.json'):
        exporter.require_source(source)
