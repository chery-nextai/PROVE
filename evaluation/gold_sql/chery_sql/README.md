# Chery-SQL

This directory contains only the latest decision-based Chery-SQL exports and their source manifests. Historical versions and audit records are kept outside this directory in local `topline/outputs/` archives.

| Dataset | Gold file | Tasks | Family / dialect |
| --- | --- | ---: | --- |
| Spider | spider.jsonl | 1034 | spider / sqlite |
| CSpider | cspider.jsonl | 1034 | spider / sqlite |
| Spider-Syn | spider-syn.jsonl | 1034 | spider / sqlite |
| Spider-DK | spider-dk.jsonl | 535 | spider / sqlite |
| Spider-realistic | spider-realistic.jsonl | 508 | spider / sqlite |
| BIRD SQLite | bird-sqlite.jsonl | 500 | bird / sqlite |
| BIRD MySQL | bird-mysql.jsonl | 500 | bird / mysql |
| BIRD PostgreSQL | bird-postgresql.jsonl | 500 | bird / postgresql |

## Source and review decisions

Exports follow the corresponding `gold_review` workbook in COVER/benchmark/candidates/Chery. Source workbooks are not required for evaluation. Each manifest records its workbook hash, task count and decision counts.

| Decision | Selected SQL column |
| --- | --- |
| auto-official, official, official/final | official_sql |
| final | final_sql |
| curated | curated_sql |
| candidate | candidate_sql |
| custom | human_sql |

Empty decisions fall back to official SQL (`unreviewed_official_fallback`). Missing custom SQL is explicitly marked `custom_missing_official_fallback`; these fallbacks are not human confirmations. Automatic selections are not manual adjudications.

Records retain review status, selected column, review context and source alignment. `source_official_matches` compares the workbook's official SQL with the repository's official benchmark; a difference is not automatically an error. `changed_from_official` compares SQL text against the workbook's official SQL. Reviewer identities and detailed execution rows are omitted.

The latest exports include the corrected CSpider qids 387/388, Spider-Syn qids 132/158, and BIRD PostgreSQL qid 420. Spider qid 464 explicitly selects official SQL. All six SQLite sets have executable selected gold after these corrections. The two native BIRD dialects passed static parsing; this update did not validate them against running native services. Executability does not establish semantic correctness or complete human review. CSpider has 314 source-official differences; the source workbook marks them in column BD. BIRD PostgreSQL still contains unresolved official fallbacks.

## Evaluation

Run from the PROVE repository root after installing dependencies and preparing databases:

```bash
python -m topline evaluate --dataset spider --gold chery \
  --cases /path/to/cases.jsonl --output /path/to/new-score
```

Use `--gold official` for the official gold; benchmark defaults remain official. The topline entry supports Spider and BIRD SQLite. Other datasets use the core entry, for example:

```bash
python -m prove evaluate --cases /path/to/cspider-cases.jsonl \
  --gold evaluation/gold_sql/chery_sql/cspider.jsonl --family spider --dialect sqlite \
  --db-root data/cspider/database --output /path/to/new-score
```

For native BIRD, use `--family bird --dialect mysql` or `postgresql` and `--connections /path/to/connections.json`, mapping db_id to connection environment-variable names. Credentials must not be stored in this directory.

Success: `summary.json`, `evaluation.jsonl` and `manifest.json` are written. A complete execution score requires `valid=true` and zero unscoreable cases. Gold errors must be reported separately, without silently dropping tasks. Evaluation uses saved predictions and does not invoke models.

## Rebuild an export

```bash
python -m pip install '.[curation]'
python scripts/export_chery.py --review /path/to/gold_review.xlsx \
  --official evaluation/gold_sql/official_sql/spider.jsonl --output /path/to/new-spider.jsonl
```

The exporter refuses to overwrite existing output and rejects source alignment differences by default. `--audit-source` explicitly preserves and flags source differences or parse errors; it does not approve them. Specify `--dialect mysql` or `postgres` for native source parsing. Review a new export before replacing the latest file.
