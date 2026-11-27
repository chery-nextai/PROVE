# Baseline comparison

Fixed-candidate, budgeted adaptations of MapleDoctor, PV-SQL and Self-Refine compare repairs with PROVE and EFR on the same inputs. `unchanged` is the zero-call control. These adapters do not reproduce the upstream generation stages or claim the published native scores.

## Run

From the repository root, install `.[test]`, prepare databases using [data instructions](../data/README.md), and configure the private `PROVE_*` endpoint variables.

```bash
python experiments/comparison/pipeline_baselines.py --help
python experiments/comparison/pipeline_baselines.py --datasets spider --methods self_refine --execute
```

Without `--execute`, the pipeline prints a plan. Execution sends questions, schema and evidence to the endpoint and may incur costs. The default selects one question and one run per combination. Add `--full` for all questions. See [comparison](../experiments/comparison/README.md) for output paths and resource options.

Success requires completed state, technical health and valid independent evaluation. Inspect failures as well as EX; a saved fallback SQL can remain scoreable after a model failure. Gold is excluded from repair.

## Implementation

| Module | Responsibility |
| --- | --- |
| `protocol.py` | Frozen input and database validation; gold-free task selection |
| `runtime.py` | Method dispatch, budgets, checkpoints and implementation identity |
| `common.py` | Upstream-style free-text transport and request accounting |
| `analysis.py` | Paired-input and run-health checks |
| `resources.py` | Explicit Maple preparation and resource identity checks |
| `methods/` | [MapleDoctor](methods/maple/README.md), [PV-SQL](methods/pv_sql/README.md), [Self-Refine](methods/self_refine/README.md) |
| `suite.py`, `configs/` | Advanced explicit matrices and settings |
| `tests/` | Offline regression checks |

External methods reuse storage and concurrency without entering PROVE's controller. PROVE and EFR reuse their main implementations. The advanced `python -m topline` CLI supports prepare/run/evaluate/suite; `suite --protocol full` explicitly selects three repeats, unlike the recommended single-run comparison pipeline. The core wheel does not include these source-checkout tools.

## Resource accounting

Each non-control method pays one database-interface call for its initial schema snapshot. Cached schema access is not charged again; internal PRAGMA statements belong to that snapshot. Counts are interface requests, not SQLite connections. Maple setup scans and vector retrieval are reported separately. Missing token usage is unknown rather than zero.

Maple requires validated local embedding and Qdrant resources; missing resources block execution. Use `topline/configs/maple-resources.example.json` with setup limits identical to preparation. Dataset-specific suite options may use `{"maple":{"spider":{...},"bird-sqlite":{...}}}`; single-method run takes that dataset's direct resource object. Follow the method guide before running it. No index, service or model is installed automatically.

Use the same candidates, model, budget, gold and dataset coverage when comparing methods. Report fixes, regressions, failures and resource costs alongside EX. Chery-SQL is a separate supplemental evaluation reference. Method adaptations and pending redistribution terms are documented in the method directories and [third-party notices](../THIRD_PARTY_NOTICES.md).
