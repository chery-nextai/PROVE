"""Dedicated paper experiment entry; reuse experiments.run."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.run import main

if __name__ == '__main__':
    main(['--suite', 'generalization', *sys.argv[1:]])
