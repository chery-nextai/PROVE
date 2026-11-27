# Configuration

| File | Purpose |
| --- | --- |
| `repair_settings.json` | Repair budgets, timeouts, concurrency, request options and trace retention |
| `benchmarks/<dataset>.json` | Task, candidate, database and gold paths |
| `models/endpoint_profiles.json` | Model identities and environment-variable mappings for generalization |
| `experiments/baseline_resources.json` | Maple retrieval resources and embedding cache |
| `experiments/exploratory_qids.json` | Fixed question selection for budget and interaction experiments |
| `connections.example.json` | Native database IDs mapped to private environment-variable names |

Set `PROVE_BASE_URL`, `PROVE_MODEL` and `PROVE_API_KEY` outside Git. Model alias files are descriptive metadata, not repair settings. Profile identities and mappings can be edited to use another deployment.

```bash
prove run --dataset spider --settings configs/repair_settings.json --limit 1 --output outputs/spider-new
python scripts/check_benchmarks.py --deep
```

Repair sends inputs to the configured model and may incur costs. Data checks only read local files; native readiness means seed files exist, not that a service is ready. Resume requires identical settings and inputs. Use a new output directory when changing configuration.
