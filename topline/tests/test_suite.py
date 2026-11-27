from pathlib import Path
import pytest
from topline.runtime import run,source_hash
from topline.resources import local_identity


def test_outputs_in_source_tree_rejected_before_data_access():
    root=Path(__file__).resolve().parents[2]
    with pytest.raises(ValueError,match='topline/outputs'):
        run(root,'spider','unchanged','missing',root/'topline/runs/r1')


def test_binary_resource_changes_bound_to_identity(tmp_path):
    index=tmp_path/'index';index.mkdir();(index/'vectors.bin').write_bytes(b'A')
    before=local_identity(index)
    (index/'vectors.bin').write_bytes(b'B')
    assert local_identity(index)!=before
    (index/'.lock').write_text('transient')
    assert '.lock' not in local_identity(index)


def test_resource_symlink_rejected(tmp_path):
    index=tmp_path/'index';index.mkdir()
    target=tmp_path/'target';target.write_bytes(b'A')
    (index/'vectors.bin').symlink_to(target)
    with pytest.raises(ValueError,match='symlinks'):
        local_identity(index)


def test_suite_outputs_rejected_before_mutation():
    from topline.suite import execute
    root=Path(__file__).resolve().parents[2]
    with pytest.raises(ValueError,match='topline/outputs'):
        execute(root,root/'topline/runs/must-not-create')
