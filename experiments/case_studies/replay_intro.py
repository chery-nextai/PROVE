"""Replay the selected Spider qid885 using saved responses and local SQL execution.

Run from the repository root; see --help for required inputs. Execution may query local databases. Model runs require a configured endpoint and may incur costs; recorded replay does not contact a model.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/case_studies/replay_intro.py
    .venv/bin/python experiments/case_studies/replay_intro.py --help
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.replay_case import main
if __name__=='__main__':main()
