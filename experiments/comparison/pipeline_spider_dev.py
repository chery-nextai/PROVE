"""Run the comparison repair and evaluation pipeline.

Run from the repository root. Without --execute, print the plan. Defaults use small smoke runs; --full selects the full experiment scope. Model execution sends questions, schema and evidence to the configured endpoint and may incur costs. Without --resume, execution replaces the selected date cell and its trajectory. Use --resume only for an identical interrupted run; use another date to retain old results. Success: completed state, technical_smoke_pass=true and valid scores. See the directory README for data, model and output details.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/comparison/pipeline_spider_dev.py --limit 1 --execute
    .venv/bin/python experiments/comparison/pipeline_spider_dev.py --full --date YYYY-MM-DD --execute
    .venv/bin/python experiments/comparison/pipeline_spider_dev.py --help
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.shared.repair_pipeline import parser, run_pipeline, main

if __name__ == '__main__':
    main(dataset='spider')
