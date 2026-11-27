"""Run the efficiency repair and evaluation pipeline.

Run from the repository root. Without --execute, print the plan. Defaults use small smoke runs; --full selects the full experiment scope. Model execution sends questions, schema and evidence to the configured endpoint and may incur costs. Use a new --date for changed settings; --resume requires an identical run. Success: completed state, technical_smoke_pass=true and valid scores. See the directory README for data, model and output details.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/efficiency/pipeline_interactions.py
    .venv/bin/python experiments/efficiency/pipeline_interactions.py --execute
    .venv/bin/python experiments/efficiency/pipeline_interactions.py --full --date YYYY-MM-DD --execute
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from experiments.shared.efficiency_pipeline import main
if __name__=='__main__':main('interactions')
