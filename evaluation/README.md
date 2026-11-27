# SQL inputs and evaluation references

- `candidate_sql/`: frozen initial SQL, used by repair methods and candidate evaluation.
- `gold_sql/official_sql/`: normalized official references.
- `gold_sql/ts_sql/`: Spider-series TS-SQL references.
- `gold_sql/chery_sql/`: Chery-SQL decisions and provenance.

Gold is loaded only by scoring, never by online repair. Dataset filenames and IDs must align with `data/<dataset>/tasks.jsonl`. Different gold sets define different evaluation conditions and must be reported separately.

```bash
prove evaluate --cases /path/to/cases.jsonl \
  --gold evaluation/gold_sql/official_sql/spider.jsonl \
  --db-root data/spider/database --output outputs/spider-score
```

Scoring runs local read-only SQL and writes a new directory without model calls. Inspect `report.md`, `summary.json`, `evaluation.jsonl` and `manifest.json`. A complete evaluation requires valid scores, expected coverage and no unscoreable cases. For BIRD use `--family bird`; native dialects also require `--dialect` and `--connections`. See [native setup](../docs/native-databases.md).
