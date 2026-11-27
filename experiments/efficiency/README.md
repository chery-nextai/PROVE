# Efficiency

| Entry point | Scope |
| --- | --- |
| `pipeline_resources.py` | Repair, score and summarize calls, known tokens and latency |
| `pipeline_budget.py` | Fixed 10-configuration budget matrix: 1,200 full instances |
| `pipeline_interactions.py` | Fixed 49-configuration interaction matrix: 5,880 full instances |

Prepare data and configure `PROVE_*`. Model identity is taken from the endpoint, not fixed by the script. Run from the repository root:

```bash
python experiments/efficiency/pipeline_resources.py --datasets spider --methods prove --execute
python experiments/efficiency/pipeline_budget.py --execute
python experiments/efficiency/pipeline_interactions.py --execute
```

Choose the required experiment. Without `--execute`, inspect the plan. Defaults use one question or matrix instance per dataset and one run per combination. `--limit N` selects N questions per dataset for resources, or N instances per dataset for matrices. `--full` selects all registered questions for resources or the fixed 60+60-question configuration matrix for sweeps. Full sweeps are not full benchmarks. Use an unused `--date`; resume requires identical settings. Started requests without final responses require investigation rather than automatic retransmission.

Resource scores: `resources/<dataset>/<method>/<model>/<date>/`; traces: `trajectories/efficiency/resources/<dataset>/<method>/<model>/<date>/`. Sweep scores and figures: `<budget|interactions>/<model>/<date>/`, with dataset/configuration cells. Sweep traces: `trajectories/efficiency/<budget|interactions>/<model>/<date>/`. Repeated question IDs across configurations cannot be scored as one ordinary method run.

Success requires completed state, technical health and valid scoring. Read `report.md`, `summary.json` and `resources.json` where applicable. Paper curves are generated only for complete valid matrices, using Spider TS-SQL and BIRD official gold. Smoke results do not produce paper curves.

Statistics cover final task logs, not the complete orphan/inflight HTTP ledger. Unknown tokens are not zero; inspect `usage_missing_calls`. P95 uses the lower order statistic. Single runs are not repeated means or standard deviations. Larger budgets need not improve accuracy. Plotting and statistics are shared implementations under `experiments/shared/`.
