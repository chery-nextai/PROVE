# Comparison

`pipeline_spider_dev.py` and `pipeline_bird_sqlite.py` run PROVE on their named datasets. `pipeline_baselines.py` runs MapleDoctor, PV-SQL, Self-Refine and EFR on the same frozen candidates. External methods are fixed-candidate, budgeted adaptations, not reproductions of their original leaderboard scores.

```bash
python experiments/comparison/pipeline_spider_dev.py --limit 1 --execute
python experiments/comparison/pipeline_bird_sqlite.py --limit 1 --execute
python experiments/comparison/pipeline_baselines.py --datasets spider --methods efr --limit 1 --execute
```

Run one selected command after preparing data and setting `PROVE_*`. Without `--execute`, inspect the plan. `--full` selects all questions; use `--date YYYY-MM-DD` to select the result cell. Execution without `--resume` replaces that cell and its trajectory, including a smaller smoke run. Use another date to retain old results. `--resume` continues identical inputs and settings without restarting completed cases. Maple additionally requires the isolated dependencies and validated resources described in [topline](../../topline/README.md).

Scores: `<dataset>/<method>/<model>/<date>/`. Each directory contains `pipeline.json`, `summary.json`, `report.md` and gold-specific subdirectories. Spider uses official/ts/chery; BIRD uses official/chery. Trajectories are saved separately under `trajectories/`.

Success requires completed state, `technical_smoke_pass=true`, valid scores and expected coverage. Inspect failures even when fallback SQL can be scored. `analyze_gold_changes.py` compares label changes; it does not perform repair.
