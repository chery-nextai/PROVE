# Auxiliary tools

| Tool | Purpose |
| --- | --- |
| `check_benchmarks.py` | Validate task/candidate/gold alignment and local database files |
| `download_bird_databases.py` | Download and verify pinned BIRD database layers |
| `export_chery.py` | Export Chery-SQL from reviewed workbooks |
| `replay_case.py` | Replay recorded Spider qid885 responses |

Run from the repository root. Use `--help` for inputs and options. Data checks are local and make no model calls; native checks do not certify a running service. Downloads consume network/disk; exports write files; replay executes local SQL without model requests. Paper experiments use the pipelines under `experiments/`.
