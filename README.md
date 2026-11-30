# PROVE

<p align="center"><strong>Progressive Repair of Text-to-SQL with On-Demand, Verifiable Evidence</strong></p>

<p align="center">Chery NextAI Research Institute, Chery Group</p>

PROVE repairs an existing SQL candidate against a question and a database. It grounds task requirements, gathers database evidence when needed, proposes linked SQL edits, reviews the complete change, and updates the candidate only after acceptance. It returns the latest accepted candidate if further repair fails or runs out of budget.

This repository provides the paper implementation and experiment pipelines. [Quickstart](docs/quickstart.md) · [Method and modules](docs/method.md) · [Data](data/README.md) · [Reproduction](docs/reproduction.md) · [Verification and release status](docs/verification.md).

## ✨ Updates

- The repository contains the PROVE controller, independent evaluation, reproducible experiment pipelines, and selected 27B SQL repair trajectories.
- Large databases, model caches, runtime outputs, and private credentials remain local and are prepared from pinned manifests.

## 🚀 Install

Use Python 3.11 or newer. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
```

Success: `prove --help` lists `demo`, `run`, `prepare-data`, `check-data`, and `evaluate`. Install `.[native]` additionally for MySQL/PostgreSQL.

## 🧪 Run without an account

The demo creates a small SQLite database and exercises a rejected join-only change followed by a linked join/count repair. Its model responses are constructed fixtures; no model service is contacted.

```bash
prove demo --output outputs/demo
```

Success: `verified`, zero network requests, and rows containing `John 0` and `Brittany 0`. This validates the control loop, not model semantic accuracy. The actual paper qid 885 trajectory is separately provided in `trajectories/spider_885`; it did not propose a join-only intermediate SQL.

## 📊 Run a benchmark

Tasks, frozen candidates, gold, and database manifests are included. Large databases are excluded from Git. Download/extract the matching publisher release using [data/README.md](data/README.md), then import verified copies:

```bash
prove prepare-data --dataset spider --from /path/to/extracted-release
prove check-data --dataset spider --deep
```

Success: `ready: true`. The importer verifies hashes and refuses mismatched existing files. All commands use the repository root by default; use `--root /path/to/PROVE` when invoking elsewhere.

Configure an OpenAI-compatible model endpoint. Running the next command sends questions, schema, and sampled database evidence to that endpoint and may incur inference cost:

```bash
export PROVE_BASE_URL=http://localhost:8000/v1
export PROVE_MODEL=your-served-model-name
export PROVE_API_KEY=your-key
prove run --dataset spider --settings configs/repair_settings.json --output outputs/spider
```

Success: `cases.jsonl` contains all task results and `usage.json` records completion and request counts. `--limit 5` selects the first five tasks. Resume the identical run with `--resume`; completed failures are retained, not silently retried. Use a new output directory for a changed experiment.

Detailed trajectories are saved by default (`--trace-mode full`). Use `--trace-mode off` to omit `trace`, `model_log`, and `diagnosis` from checkpoints/results while keeping SQL, status and usage for scoring. This only changes output retention, not repair decisions or model calls. See [trajectory generation and replay](trajectories/README.md) for Spider/BIRD commands and storage choices.

```bash
prove evaluate --cases outputs/spider/cases.jsonl --gold evaluation/gold_sql/official_sql/spider.jsonl \
  --db-root data/spider/database --output outputs/spider-official
```

Success: `summary.json`, `evaluation.jsonl`, and `report.md`. Score against `evaluation/gold_sql/chery_sql/spider.jsonl` or `evaluation/gold_sql/ts_sql/spider.jsonl` separately; gold never enters online repair.

## 🛠️ Python API

```python
from prove import repair_sql

result = repair_sql(
    question="Return the name and friend count of every student.",
    candidate_sql="SELECT name, COUNT(*) FROM ...",
    database="/path/to/database.sqlite",
)
print(result["final_sql"], result["repair_decision"])
```

Supply a `client=` and/or a database adapter for custom deployments or replay. See [method.md](docs/method.md) for contracts and evidence boundaries.

## 🗺️ Repository map

| Location | Purpose |
| --- | --- |
| `src/prove/pipeline.py`, `stages.py` | Progressive proposal/review/update loop |
| `contracts.py`, `prompts.py`, `evidence.py` | Structured responses, prompts, observations and references |
| `schema.py`, `sql.py`, `diagnostics/` | Metadata, actual SQL changes and low-cost findings |
| `models.py`, `database.py`, `native_execute.py` | Model requests and bounded read-only execution |
| `runtime/` | Budgets through configured clients, checkpoints and batch recovery |
| `src/prove/evaluation/` | Independent official evaluation adapters and preserved vendor sources |
| `src/prove/experiments/` | EFR and the paper's component replacement policies |
| `data/`, `evaluation/candidate_sql/`, `evaluation/gold_sql/` | Separated benchmark inputs, candidates and official / TS-SQL / Chery-SQL evaluation references |
| `experiments/` | Paper experiment launch and scoring scripts |
| `tests/` | Portable regression tests and explicitly marked database integration checks |

## ✅ Verification

```bash
python -m pytest tests topline/tests -q
# With prepared Spider databases:
python scripts/replay_case.py
```

These commands make no model requests. Database-dependent integration tests explicitly skip when publisher databases are absent; use `-m "not integration"` for the portable suite and `-m integration` after data preparation. See [test guide](tests/README.md). Real replay requires the prepared Spider database. Historical result reconstruction, offline replay, and fresh inference are different checks; none is a proof of semantic correctness.

The maintained repository is [chery-nextai/PROVE](https://github.com/chery-nextai/PROVE). Final paper metadata remains pending confirmation. Third-party materials retain their own terms; see [NOTICE.md](NOTICE.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Generalization repair-and-evaluation pipelines: [datasets, languages, SQL dialects, and model scales](experiments/generalization/README.md).

For paper experiments, use the category pipelines in [experiments](experiments/README.md). They default to small smoke runs; full runs require `--full`. `experiments/run.py` and `python -m topline suite` are advanced matrix tools, not additional required quickstart steps. Local business-project snapshots and manuscript working copies are excluded from Git and source distributions.

Recorded [Spider-series 27B trajectories used as Chery-SQL construction references](trajectories/chery_sql/README.md) are included for inspection. They preserve the original run records and are distinct from current-version reproduction results.

## 📝 Citation

Citation metadata is provided in [CITATION.cff](CITATION.cff). Final manuscript publication details will be added after confirmation.

## 📄 License

The PROVE-authored code is currently provided for internal review while institutional license review is pending. No project-wide open-source license is granted by this snapshot. See [LICENSE](LICENSE). Third-party code and data retain their original terms.
