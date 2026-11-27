# Reproduction

This repository separates three forms of evidence.

1. **Archived result reconstruction** checks saved SQL/score alignment, integer totals, and repeated-run means/sample SD. It makes no inference requests. Archived scores are not a new execution of SQL.
2. **Offline trajectory replay** supplies recorded model responses to the actual HTTP serialization and SQL execution loop. It checks control behavior and protocol equivalence, not current model accuracy.
3. **Fresh inference** calls a configured endpoint. It may incur cost and need not reproduce historical model outputs even with temperature zero.

## Temporary COVER archive (optional)

The archive is migration evidence under `temp_cover/`, excluded from the release. It may be removed after evidence retention is resolved; this section and the archive verification then no longer apply. New experiment scripts are in [experiments/README.md](../experiments/README.md).

```bash
python temp_cover/verify_archive.py
```

Success: 24 generalization values and the selected primary score files are verified; repeat groups contain exactly R1/R2/R3. `temp_cover/paper_results/provenance/sources.json` records the source hashes. Compact predictions and archived integer scores are available only in that optional local archive; they are not included in the public checkout. Large request traces remain excluded.

The main generalization figure uses preselected single complete runs. The primary PROVE/EFR comparison uses the fixed 27B R1 across Spider and BIRD SQLite. Ablation and resource summaries use three runs with sample standard deviation (`ddof=1`); do not replace a mean with one selected run or treat repeated questions as independent new tasks.

The integer score records retain unscoreable tasks. CSpider's reported denominator is 1,033 of 1,034; native PostgreSQL 14B retains the recorded comparison-error-as-wrong policy. Failures deliver the saved fallback SQL and are not dropped. Model family differs across the actual identities `Qwen38-27B`, `Qwen3-14B`, `Qwen35-9B`, so scale results do not isolate parameter count alone.

`temp_cover/paper_results/paper_snapshot/local-paper-tables.tex` preserves extracted tables from the local manuscript source and its hash. It is a traceable local reference, not a claim that the live Overleaf project has been re-synchronized or that publication metadata is final.

## Execute saved SQL again (optional local archive required)

After preparing Spider databases, the following independently scores the compact archived predictions:

```bash
prove evaluate --cases temp_cover/paper_results/predictions/spider/spider.prove.predictions.jsonl \
  --gold evaluation/gold_sql/ts_sql/spider.jsonl --db-root data/spider/database \
  --workers 8 --output outputs/reference-spider-ts
```

Success: 834 candidate-correct and 898 final-correct out of 1,034 under the default Spider comparison. Official and Chery-SQL are evaluated separately. Spider's official preprocessing removes DISTINCT by default; `--keep-distinct` is an explicitly different evaluation. BIRD compares sets of typed tuples with upstream semantics. Native gold/prediction use the same target database; no translation comparator is involved.

Repeated execution can expose runtime-dependent differences and must record them instead of overwriting archived labels. Full BIRD query re-execution is resource-intensive; it has not been implied by archive checks.

## Actual qid 885

Recorded case files live in `trajectories/spider_885/`. See `trajectories/README.md` for the trace code and the distinction between runtime outputs and curated replay records.

```bash
python scripts/replay_case.py
```

Success: `matched: true`, four replayed model calls, three repair database calls, and zero model-network requests. This is the actual preselected R1 trajectory. The separate `prove demo` is a constructed fixture illustrating the join-only rejection loop, not a fabricated history for qid 885.

## Fresh comparison and component experiments

All use the same configurable per-question budgets and frozen candidates:

```bash
prove run --dataset spider --method efr --settings configs/repair_settings.json --output outputs/efr
prove run --dataset spider --method without_task_grounding --output outputs/no-grounding
prove run --dataset spider --method without_adaptive_probes --output outputs/no-probes
prove run --dataset spider --method execution_only_acceptance --output outputs/execution-only
```

These commands send inference requests. Default `--method prove` remains the complete framework. `without_low_cost_findings` and `without_incremental_update` are retained for source reproducibility. Execution-only acceptance replaces the review component and changes feedback, call reservation, and stopping; it is not removal of one judgment while all other behavior stays fixed. Independent update retains a delivery buffer and is not deletion of all candidate-update behavior.

Experiment output directories bind method, model, settings, source implementation, tasks, and databases. Use one directory per repeat and configuration. No output is selected by final EX.

## Trace availability

`cases.jsonl` includes model logs and sampled database evidence. `usage.json` reports request accounting, including unknown usage. Archived CSV resource totals include historical in-flight/orphan requests where documented; summing only final-case logs is not a replacement for that ledger.

Full historical request ledgers and workbooks have no confirmed public download location yet. They are not copied into the release or assigned invented URLs. Public release therefore remains subject to the limitations in `verification.md`.

`temp_cover/paper_results/resources/resource-measurements.jsonl` contains 9,204 compact task measurements from the three complete PROVE/EFR runs. Calls and recorded tokens match the displayed tables. The displayed P95 values match the lower order statistic, rather than linear interpolation; `temp_cover/paper_results/resources/resources.json` retains both definitions. Recomputed Spider PROVE mean-of-run medians is 17.6547356 seconds (17.65 at two decimal places), whereas the local manuscript displays 17.66. This 0.01-second display discrepancy remains explicitly unresolved; no archived measurement or manuscript value was changed to force agreement.
