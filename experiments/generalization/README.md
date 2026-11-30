# Generalization

| Entry point | Datasets | Default models |
| --- | --- | --- |
| `datasets/pipeline.py` | Spider-DK, Spider-realistic, Spider-Syn | Qwen38-27B |
| `languages/pipeline.py` | CSpider | Qwen38-27B |
| `sql_dialects/pipeline.py` | BIRD MySQL/PostgreSQL | Qwen38-27B |
| `model_scales/pipeline.py` | All eight registered datasets | Qwen3-14B, Qwen35-9B |

Profiles in `configs/models/endpoint_profiles.json` map model aliases to private environment-variable names and validate actual model identities. Use `--datasets` and `--models` to filter allowed combinations. Model families differ; scale comparisons do not isolate parameter count alone.

```bash
python experiments/generalization/datasets/pipeline.py --env-file /path/to/private.env
python experiments/generalization/datasets/pipeline.py --env-file /path/to/private.env --execute
```

The first command prints a plan. The second runs one question per combination and scores the same predictions against each gold. Configure variables from `.env.example`; shell variables take precedence over the optional simple KEY=value file. The file is not executed as shell or copied to results.

Native dialects require `.[native]` and separate `--mysql-connections` / `--postgresql-connections` mappings from database IDs to private DSN environment-variable names. See [native setup](../../docs/native-databases.md). No SQLite substitution is made. Fingerprint checks scan native contents before and after repair.

Add `--full --date YYYY-MM-DD` for all selected questions. Execution without `--resume` replaces the selected date cell and its trajectory, including smaller smoke runs. Use another date to retain old results; `--resume` requires an identical identity. Execution may incur model costs. Success requires completed state, technical health, valid scoring and expected coverage; fallback SQL can be scoreable even after model failure.

Scores: `<group>/<dataset>/prove/<model>/<date>/`. Trajectories: `trajectories/<dataset>/prove/<model>/<date>/`. Spider dev scores official/ts/chery; other datasets score official/chery. `run_cross_dataset.py` is an advanced repair-only matrix tool, not the recommended repair-and-score entry.
