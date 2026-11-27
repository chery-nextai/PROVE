# Frozen candidate SQL

These are complete SQL queries supplied before repair. They contain no gold labels or repair outputs. There is no need to rerun the candidate generator.

| Dataset | Cases | Generator |
| --- | ---: | --- |
| Spider | 1,034 | Released DAIL-SQL GPT-4 predictions, without self-consistency |
| CSpider | 1,034 | DAIL-SQL reproduction, Qwen38-27B |
| Spider-Syn | 1,034 | DAIL-SQL reproduction, Qwen38-27B |
| Spider-realistic | 508 | DAIL-SQL reproduction, Qwen38-27B |
| Spider-DK | 535 | DAIL-SQL reproduction, Qwen38-27B |
| BIRD SQLite | 500 | DeepEye-SQL reproduction, Qwen38-27B in supplied metadata |
| BIRD MySQL | 500 | Independent target-dialect DeepEye-SQL predictions |
| BIRD PostgreSQL | 500 | Independent target-dialect DeepEye-SQL predictions |

The native BIRD files are target-dialect predictions, not SQLite translations. Their generation model is not independently specified in the supplied files. Candidate-generation models and repair models are separate identities.

Each JSONL record contains `qid`, `db_id` and `candidate_sql`. Questions and permitted context are in `data/`; the loader joins by ID and validates alignment. Source identities, counts and hashes are in [data manifests](../../data/manifests/).

```bash
prove check-data --dataset spider --deep
prove run --dataset spider --limit 1 --output outputs/spider-new
```

The first command validates local inputs and database hashes. The second requires a model endpoint and may incur costs. Supply custom predictions through `--candidates /path/to/candidates.jsonl`; do not overwrite frozen files. Preserve upstream terms in `licenses/` and [third-party notices](../../THIRD_PARTY_NOTICES.md).
