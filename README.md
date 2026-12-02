<h1 align="center">PROVE</h1>
<p align="center"><strong>Progressive Repair of Text-to-SQL with On-Demand, Verifiable Evidence</strong></p>
<p align="center">Weifeng Xu · Shiqi Fan · Hai Liu · Hanling Yi · Changwang Zhang · Chuang Dai</p>
<p align="center">NEXTAI Research Institute, Chery Group</p>
<p align="center"><a href="https://www.overleaf.com/project/6b04043cbb84acfb477791df">Manuscript workspace</a> · <a href="docs/quickstart.md">Quickstart</a> · <a href="docs/method.md">Method</a> · <a href="data/README.md">Data</a> · <a href="docs/paper-alignment.md">Paper-to-code audit</a></p>

## 💡 Why PROVE?

A query can execute successfully and still answer the wrong question. For example, an inner join drops students with no friends. A left join restores them, but `COUNT(*)` then reports one friend for an unmatched student. The join and count must be repaired together.

PROVE repairs existing SQL through three stages: **Task Grounding**, **Progressive Evidence-Guided Proposal**, and **SQL Proposal Review**. Accepted proposals update the current candidate; further diagnosis and review share the same per-question budgets. The latest accepted SQL is retained if a later attempt fails.

```mermaid
flowchart LR
    Q[Question and context] --> G[Task Grounding]
    G --> P[Evidence-Guided Proposal]
    C[Candidate SQL and database] --> P
    P --> R[SQL Proposal Review]
    R --> U[Candidate Update]
    R -->|More evidence or revision| P
    U -->|Next diagnosis within budget| P
    U --> O[Latest accepted SQL]
```

Chery-SQL provides separately curated evaluation references. Gold SQL is loaded only for scoring, after repair. Benchmark inputs, model outputs, official references, TS-SQL-based references, and Chery-SQL remain distinct.

## 📣 Updates

- **2026-12-02:** Added manuscript authors, citation information, and an explicit paper-to-code audit. The manuscript is complete; publication venue, DOI, and a public paper URL have not been supplied.
- Includes SQLite/MySQL/PostgreSQL repair, experiment entry points, fixed-candidate baseline adaptations, and selected Spider-series 27B reference trajectories.

## 📊 Reproduce the paper

| Experiment | Entry point | Scope |
| --- | --- | --- |
| Main comparison | `experiments/comparison/` | Spider dev and BIRD SQLite; same frozen candidates per method |
| Generalization | `experiments/generalization/` | Dataset, language, SQL dialect, and model-scale groups |
| Component ablations | `experiments/ablation/pipeline.py` | Task Grounding and model-requested probe replacements |
| Resource accounting | `experiments/efficiency/pipeline_resources.py` | Calls, known tokens, and latency |
| Exploratory sweeps | `experiments/efficiency/pipeline_{budget,interactions}.py` | Frozen 60+60-question matrices; **not the manuscript's full-benchmark curves** |
| Case studies | `experiments/case_studies/` | Recorded replay, selected traces, and public error patterns |

Start with the account-free demo below. Then prepare data and run a small pipeline before a full experiment. See [experiment instructions](experiments/README.md) and the [critical audit](docs/paper-alignment.md). Current pipelines and local fresh runs do not establish exact reproduction of every manuscript table.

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

The maintained repository is [chery-nextai/PROVE](https://github.com/chery-nextai/PROVE). See the [paper-to-code audit](docs/paper-alignment.md) for supported protocols and remaining gaps. Third-party materials retain their own terms; see [NOTICE.md](NOTICE.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Generalization repair-and-evaluation pipelines: [datasets, languages, SQL dialects, and model scales](experiments/generalization/README.md).

For paper experiments, use the category pipelines in [experiments](experiments/README.md). They default to small smoke runs; full runs require `--full`. `experiments/run.py` and `python -m topline suite` are advanced matrix tools, not additional required quickstart steps. Local business-project snapshots and manuscript working copies are excluded from Git and source distributions.

Recorded [Spider-series 27B trajectories used as Chery-SQL construction references](trajectories/chery_sql/README.md) are included for inspection. They preserve the original run records and are distinct from current-version reproduction results.

## 📝 Citation

```bibtex
@unpublished{xu2026prove,
  title={PROVE: Progressive Repair of Text-to-SQL with On-Demand, Verifiable Evidence},
  author={Xu, Weifeng and Fan, Shiqi and Liu, Hai and Yi, Hanling and Zhang, Changwang and Dai, Chuang},
  year={2026},
  note={Manuscript}
}
```

See [CITATION.cff](CITATION.cff). The Overleaf workspace may require access; it is not a public paper archive. No acceptance, DOI, or arXiv identifier is asserted.

## 📄 License and third-party materials

The current [LICENSE](LICENSE) is an internal-review notice and grants no open-source redistribution permission. Public release requires resolving this restriction and the MapleDoctor-derived source terms. See [third-party notices](THIRD_PARTY_NOTICES.md). Publisher databases and model weights are downloaded separately.
