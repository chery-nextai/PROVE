# Component ablations

`pipeline.py` runs repair and independent scoring with the same infrastructure as comparison and generalization.

| Method | Behavior |
| --- | --- |
| `prove` | Complete framework |
| `without_task_grounding` | Disable task requirement extraction |
| `without_adaptive_probes` | Disable adaptive probes |
| `efr` | Execution-feedback repair reference |

```bash
python experiments/ablation/pipeline.py
python experiments/ablation/pipeline.py --datasets spider --methods prove without_task_grounding --execute
```

The first command only prints the default plan: two datasets, four methods, one question each. Choose the second command's scope as needed after setting the endpoint and preparing data. Add `--full --date YYYY-MM-DD` for a complete run. Runs may incur inference costs. Each combination runs once by default.

Scores: `<dataset>/<method>/<model>/<date>/`. Trajectories: `trajectories/<dataset>/<method>/<model>/<date>/`. Execution without `--resume` replaces the selected date cell and its trajectory. Use another date to retain old results; resume requires identical inputs and settings. A failed combination is retained and produces a failure exit status. Valid fallback scores do not imply method health.

For paired analysis, use the same dataset, gold and question IDs:

```bash
python experiments/ablation/analyze_paired.py \
  --full /path/to/prove/evaluation.jsonl \
  --variant /path/to/variant/evaluation.jsonl --output /path/to/paired.json
```

`gained` means variant-correct/full-wrong; `lost` means variant-wrong/full-correct. Unscoreable cases remain explicit.
