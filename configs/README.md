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

## Local native connections

`mysql-connections.json` and `postgresql-connections.json` map all eleven database IDs to distinct environment-variable names. Private DSNs and model endpoint values live in the ignored `native-database.env` (owner-only permissions); `native-database.env.example` contains empty database fields only.

Plan without model requests:

```bash
python experiments/generalization/sql_dialects/pipeline.py --env-file configs/native-database.env --mysql-connections configs/mysql-connections.json --postgresql-connections configs/postgresql-connections.json --full
```

Add `--execute` to run repair and scoring, incurring inference costs. Without `--resume`, the selected date cell is replaced. Shell variables take precedence over the private environment file. Local credential files must also remain excluded from release packages.
