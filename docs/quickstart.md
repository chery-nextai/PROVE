# Quickstart

Run commands from the repository root with Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
prove --help
prove demo --output outputs/demo
python -m pytest tests topline/tests -m "not integration" -q
```

Success: the demo returns `verified` with zero model-network requests, and portable tests pass. The demo uses constructed responses, not a live model.

Prepare publisher databases using [data instructions](../data/README.md). Configure `PROVE_BASE_URL`, `PROVE_MODEL` and `PROVE_API_KEY` privately. Real runs send questions, schema and evidence to that endpoint and may incur costs.

```bash
python experiments/comparison/pipeline_spider_dev.py --limit 1 --execute
```

Success requires completed pipeline state, healthy model execution and valid scores. Inspect the report and trajectory; one-question accuracy is not full benchmark performance. Add `--full` when ready. Reusing a date without `--resume` replaces that cell and its trajectory; use another date to retain old results. See [experiments](../experiments/README.md) for other categories and [native setup](native-databases.md) for MySQL/PostgreSQL.
