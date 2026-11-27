# Tests

Tests validate controller behavior, storage, input isolation, data export and experiment pipelines using local responses or explicit mocks. They do not make live model calls.

| Directory | Coverage |
| --- | --- |
| `core/` | Proposals, probes, review, failure recovery and budgets |
| `runtime/` | Checkpoints, resume, trace retention and evaluation integrity |
| `data/` | Reviewed workbook export and alignment |
| `experiments/` | Comparison, generalization, ablation and efficiency pipelines |
| `parity/` | Recorded response and parameter-variant consistency |

```bash
python -m pytest tests topline/tests -m "not integration" -q
python -m pytest tests -m integration -q -rs
python -m pytest tests topline/tests -q
```

The first command needs no publisher databases. The second selects database integration checks; missing datasets produce explicit skips with preparation instructions. The third runs all available checks. A skip is not a passed integration check. Outputs use pytest temporary directories.

SQLite integration checks execute actual queries and scoring. Native tests primarily validate forwarding and private mappings, not service availability. The baseline pipeline test uses EFR; other method implementations have tests under `topline/tests/`. Mocked results do not prove model accuracy, native end-to-end reproduction or complete paper-result reproduction. Real smoke runs use the category pipelines under `experiments/`.
