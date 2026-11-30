# Reproduction

## Fresh experiments

Prepare databases using [data instructions](../data/README.md), configure the endpoint, and select a category pipeline in [experiments](../experiments/README.md). Pipelines print a plan unless `--execute` is supplied. Execution sends benchmark context to the endpoint and may incur costs.

```bash
python experiments/comparison/pipeline_spider_dev.py --execute
```

Success requires completed state, healthy model execution, valid scoring and expected coverage. The default is a one-question smoke check; `--full` selects the complete dataset. Category comparison/generalization/ablation pipelines replace the selected date cell and its trajectory unless `--resume` is supplied. Use a separate date to retain old results; resume requires an identical run. Keep failed cases and saved fallback SQL. Do not select runs by final accuracy.

Score official, TS-SQL and Chery-SQL references separately. Spider's default preprocessing removes DISTINCT; `--keep-distinct` changes the evaluation. BIRD preserves upstream typed-tuple set comparison without added floating-point tolerance. Single-database EX is not the multi-instance test-suite metric.

Generalization uses the declared model identities `Qwen38-27B`, `Qwen3-14B` and `Qwen35-9B`; model families differ, so results do not isolate parameter count alone. Component replacements can also change feedback, call reservation and stopping; they are not identical execution paths with one label removed.

## Offline replay

```bash
python scripts/replay_case.py
```

With prepared Spider databases, success is `matched: true` with zero model-network requests. The qid885 record is an actual selected trajectory. `prove demo` instead uses constructed responses to illustrate join-only rejection followed by linked join/count repair; it is not that historical intermediate sequence.

[Spider-series 27B construction references](../trajectories/chery_sql/README.md) preserve original records used to assist Chery-SQL review. They are not current-version full reproduction results. Do not translate or regenerate their model responses.

## Evidence boundaries

Offline tests check implementation behavior; replay checks a recorded sequence; fresh inference measures the configured deployment. None alone establishes semantic correctness or full paper reproduction. Temperature zero does not guarantee identical remote outputs.

Per-case logs record probes, proposals, reviews and usage when full trace retention is enabled. Unknown token usage is not zero. Resource summaries from final case logs are not a complete orphan/inflight HTTP request ledger. Matched-repeat statistics require identical metric, gold, selection, model and settings; report all repeats rather than the best.

Full historical ledgers and review workbooks are not included and have no confirmed public download location. Current limitations and release decisions are listed in [verification](verification.md).
