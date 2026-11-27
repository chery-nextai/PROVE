# Paper experiments

Use the category pipelines below. They share the core repair and independent scoring implementations; no gold enters repair. Commands run from the repository root.

| Experiment | Entry point |
| --- | --- |
| Spider dev comparison | `comparison/pipeline_spider_dev.py` |
| BIRD SQLite comparison | `comparison/pipeline_bird_sqlite.py` |
| MapleDoctor, PV-SQL, Self-Refine and EFR | `comparison/pipeline_baselines.py` |
| Dataset, language, dialect and model generalization | `generalization/{datasets,languages,sql_dialects,model_scales}/pipeline.py` |
| Component ablations | `ablation/pipeline.py` |
| Calls, tokens and latency | `efficiency/pipeline_resources.py` |
| Budget and parameter interactions | `efficiency/pipeline_budget.py`, `efficiency/pipeline_interactions.py` |
| Selected cases | `case_studies/` |

Without `--execute`, pipelines print plans. Defaults use small smoke runs and one run per combination. `--full` selects the experiment's complete scope; budget and interaction scopes are fixed matrices, not entire benchmarks. Prepare data and configure the model first. Real execution sends questions, schema and evidence to the endpoint and may incur costs.

```bash
python experiments/comparison/pipeline_spider_dev.py --limit 1 --execute
```

Inspect `pipeline.json`, `report.md` and `summary.json`. Completion alone is insufficient: technical health and scoring validity must pass. Failures and fallback SQL are retained. Use a new date for a different scope or configuration; `--resume` requires the original identity.

Trajectories use `trajectories/<dataset>/<method>/<model>/<date>/`. Comparison scores use the same hierarchy under `experiments/comparison/`; generalization, ablation and efficiency scores remain in their category directories. Runtime outputs are ignored by Git. `experiments/run.py` and `python -m topline suite` are advanced matrix tools rather than required extra steps.

## Interpretation

- Smoke checks establish technical connectivity, not benchmark accuracy or full paper reproduction.
- Native BIRD inputs are independent target-dialect predictions. Results from other input versions are not interchangeable.
- The documented 200-row probe description differs from the 20,000-row execution bound and five-row preview; report these limits explicitly.
- Resource summaries cover recorded task logs, not a complete orphan/inflight HTTP ledger. Unknown token usage is not zero.
- Business snapshots are not distributed. Constructed public examples do not establish production repair quality.
- Repeated means and sample standard deviations require explicitly matched runs; a single run is not a repeated estimate.

See the category READMEs for model selection, commands and result layouts.
