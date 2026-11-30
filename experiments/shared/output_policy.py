"""Replace one pipeline cell while preserving its lock files."""
import shutil
from pathlib import Path
from prove.runtime.runner import run_lock


def replace_outputs(scores, trajectory):
    """Caller holds the score lock; refuse an active or symlinked trajectory."""
    scores, trajectory = Path(scores), Path(trajectory)
    if scores.is_symlink() or trajectory.is_symlink():
        raise ValueError('Refusing to replace a symlinked run directory')
    with run_lock(trajectory):
        for folder in (scores, trajectory):
            for child in folder.iterdir():
                if child.name == '.lock':
                    continue
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child)
                else:
                    child.unlink()
