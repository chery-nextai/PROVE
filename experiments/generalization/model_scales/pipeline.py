"""Run the generalization/model_scales repair and evaluation pipeline.

Run from the repository root. Without --execute, print the plan. Defaults use small smoke runs; --full selects the full experiment scope. Model execution sends questions, schema and evidence to the configured endpoint and may incur costs. Without --resume, execution replaces the selected date cell and its trajectory. Use --resume only for an identical interrupted run; use another date to retain old results. Success: completed state, technical_smoke_pass=true and valid scores. See the directory README for data, model and output details.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/generalization/model_scales/pipeline.py --env-file /path/to/private.env --mysql-connections /path/to/mysql-connections.json --postgresql-connections /path/to/postgresql-connections.json --execute
    .venv/bin/python experiments/generalization/model_scales/pipeline.py --datasets spider bird-sqlite --models 14b --env-file /path/to/private.env --mysql-connections /path/to/mysql-connections.json --postgresql-connections /path/to/postgresql-connections.json --execute
    .venv/bin/python experiments/generalization/model_scales/pipeline.py --env-file /path/to/private.env --mysql-connections /path/to/mysql-connections.json --postgresql-connections /path/to/postgresql-connections.json --full --date YYYY-MM-DD --execute
    .venv/bin/python experiments/generalization/model_scales/pipeline.py --help
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.shared.generalization_pipeline import main

if __name__ == "__main__":
    main("model_scales")
