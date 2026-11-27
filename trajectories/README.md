# Trajectories

- [Chery-SQL construction references](chery_sql/README.md): 4,145 recorded Spider-series cases with Qwen38-27B.
- [Spider qid885 replay](spider_885/): fixed input, recorded responses and expected output for one selected case.

## Read a case

`cases.jsonl` contains one JSON object per question. Use `qid` to locate it. Read `candidate_sql`, `trace`, `diagnosis`, `model_log`, `final_sql` and `status`. These are recorded observations and interactions, not hidden model reasoning. Preserve failures and empty logs when interpreting coverage. Original benchmark text and responses are not translated.

## Generate new trajectories

Prepare data and configure the model endpoint as described in the main README. The category pipelines under `experiments/` save repair trajectories automatically:

```text
trajectories/<dataset>/<method>/<model>/<date>/
├── cases.jsonl
├── manifest.json
└── usage.json
```

Real runs send questions, schema and sampled evidence to the configured endpoint and may incur inference cost. For a direct run:

```bash
prove run --dataset spider --limit 1 --trace-mode full --output outputs/spider-trace
```

`--trace-mode full` is the default and saves recorded events, diagnosis and model interactions. `--trace-mode off` omits these detailed fields from saved results; it does not reduce model calls or remove execution summaries. Changing trace mode requires a new run identity. Other datasets use their registered dataset names; native dialects additionally require a private connection mapping. Scores are saved separately by the experiment pipelines.

## Replay qid885

After preparing Spider databases:

```bash
python scripts/replay_case.py --case trajectories/spider_885
```

Success: `matched: true` and `network_requests: 0`. Replay executes local SQL with saved model responses. The separate `prove demo` uses constructed responses to exercise rejection and revision; it is not the qid885 intermediate sequence.

New runtime directories are ignored by Git. Only explicitly curated reference materials are versioned here.
