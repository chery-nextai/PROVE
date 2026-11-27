# Method and implementation

Online input consists only of `qid`, `db_id`, `question`, `candidate_sql`, and optional string-valued `context`. Gold SQL, evaluation results, difficulty, and human adjudication are prohibited. `data.py` validates this boundary before model inference.

```mermaid
flowchart LR
    G[Task grounding] --> P[Evidence-guided proposal]
    P --> R[Complete SQL proposal review]
    R --> U[Candidate update]
    R -->|missing evidence / rejected change| P
    U -->|accepted but incomplete| P
    U -->|complete or budget exhausted| F[Latest accepted SQL]
```

`pipeline.py` coordinates the state. Grounding receives raw question/context before seeing candidate SQL or schema. It generates at most five requirements with exact task quotes. Quote binding validates attribution, not semantic correctness.

Proposal chooses `inspect`, `propose`, or `finish`. Inspection executes at most two bounded read-only probes. A proposal contains complete SQL and one atomic correction unit: relevant task quote, original defect, dependency explanation, and behavior to preserve. Mutually dependent edits are reviewed together.

`stages.review_unit` derives actual changed AST aspects, binds a before/after pair ID, and requests independent review. The reviewer considers the original defect, coverage, preservation, and every changed aspect. References identify actual observations. An unresolved review can request evidence and be reviewed again. A query result, absent witness, anchored quote, or model agreement alone does not establish semantic correctness.

Only supported proposals update the candidate. An accepted partial repair can become the next starting point. If a later attempt fails, the latest accepted checkpoint remains deliverable. Repeated SQL pairs without new execution facts are not repeatedly reviewed. A semantic completion flag ends the loop; acceptance of one unit alone does not imply task completion.

## Boundaries and modification points

| Change | Module | Invariant to preserve |
| --- | --- | --- |
| Grounding/proposal/review instructions | `prompts.py` | Changes affect model behavior; give experiments new identities |
| Response fields or schema | `contracts.py` | Model-visible class names and JSON schemas are part of the protocol |
| New evidence predicate | `evidence.py` | Keep role, assertion, actual result, target SQL and interpretation separate |
| SQL change analysis | `sql.py`, `stages.py` | Review all actual changes, including output expansion |
| Diagnostic finding | `diagnostics/` | Observation is a signal, not repair authorization |
| Model backend | `models.py` | Every physical retry consumes the same question budget |
| Database backend | `database.py`, `native_execute.py` | Typed rows stay local; public samples are bounded evidence |
| Parallelism/resume | `runtime/runner.py` | Separate per-task client/cache, atomic save, frozen run identity |
| Scoring | `evaluation/` | Never import gold into repair |

The small `stages.py` module deliberately keeps coupled review behavior together rather than creating empty wrappers for each paper box. Grounding and update are explicit sections of the state machine. Models and databases remain injectable.

## Defaults and failure behavior

Paper defaults are three proposal rounds, six physical model requests, thirty database calls, five-second repair query timeout, 20,000 result rows, and non-thinking model inference. Probe-only actions also consume budget. Cache hits are counted separately from executed database calls; schema-related work follows the inherited accounting.

Default model output is limited to 2,048 tokens and temperature zero. Missing token usage remains unknown, not zero. Prompt/schema validation retries are part of the original request budget.

Two inherited crash paths now return structured failures: malformed SQL normalization and unresolved implicit foreign-key metadata. Neither creates a new repair acceptance path. `max_evidence_bytes` optionally rejects an entire oversize sample; the default `null` preserves paper behavior. This limits public sample bytes, not the driver's internal result memory. See provenance for these explicit differences.

`verified` denotes passage through this method's checks. It is not an oracle certificate. `repair_decision=abstained` does not prove the starting SQL correct.
