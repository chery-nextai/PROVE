# Case studies

| Script | Purpose | Boundary |
| --- | --- | --- |
| `replay_intro.py` | Replay Spider qid885 | Recorded responses; no model network calls |
| `run_selected_cases.py` | Run selected paper cases | New inference may differ; scoring is separate |
| `export_repair_cases.py` | Export 11 specified cases from supplied full trajectories | Preserves evidence; does not imply 11 successful repairs |
| `run_salesflow.py` | Repair caller-provided isolated SQLite business snapshots | Production snapshots and complete responses are not distributed |
| `reproduce_public_error_patterns.py` | Check constructed patterns on public databases | Does not measure PROVE production quality |

Run from the repository root and inspect each script's `--help`. Recorded replay requires prepared Spider databases:

```bash
python experiments/case_studies/replay_intro.py
```

Success: `matched=true`, `network_requests=0`. The qid885 record does not contain the constructed join-only intermediate proposal.

```bash
python experiments/case_studies/run_selected_cases.py --datasets spider --output outputs/selected-cases
```

This prints the plan. Add `--execute` after configuring the model; questions, schema and evidence are sent to that endpoint and may incur costs. Use separate scoring through `experiments/shared/scoring.py`. Selected cases are not a full benchmark. Business inputs must be authorized isolated validation snapshots, never production credentials or connections.
