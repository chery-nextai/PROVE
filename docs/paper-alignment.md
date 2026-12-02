# Paper-to-code audit

Reviewed on 2026-12-02 against the locally downloaded, previously upload-verified manuscript snapshot from the supplied Overleaf project. Live Overleaf access was unavailable during this audit. Metadata is supported by that snapshot; later edits cannot be ruled out. Paper completion and executable reproduction are separate claims.

## Method map

| Paper component | Implementation | Evidence boundary |
| --- | --- | --- |
| Task Grounding | `src/prove/pipeline.py`, `prompts.py`, `contracts.py` | Requirements are obtained before candidate/schema diagnosis |
| Progressive Evidence-Guided Proposal | `pipeline.py`, `evidence.py`, `database.py` | On-demand bounded read-only execution and structured proposals |
| SQL Proposal Review | `stages.py`, `sql.py`, `contracts.py` | Separate semantic review and programmatic checks |
| Candidate update and shared budgets | `pipeline.py`, `models.py`, `runtime/` | Retain the latest accepted candidate after subsequent failure |
| Independent evaluation | `src/prove/evaluation/` | Gold is joined to saved predictions after repair |
| Chery-SQL | `evaluation/gold_sql/chery_sql/` | Derived gold with provenance; not online repair input |

## Critical findings

| Priority | Finding | Consequence / next action |
| --- | --- | --- |
| Release blocker | LICENSE permits internal review only; MapleDoctor-derived redistribution terms remain unresolved | Do not label this snapshot open source or make it public until permission is resolved or affected material is excluded from the public repository and its history |
| Reproduction gap | Current efficiency `--full` uses 60 Spider + 60 BIRD questions, while final manuscript curves use full 1,034/500 benchmarks | Keep these entry points labeled exploratory; implement and verify the full-benchmark protocol before claiming figure reproduction |
| Reproduction gap | Manuscript ablation and resource tables report three matched runs; the fresh completion queue used one run per configuration as requested | One run cannot reproduce a sample standard deviation; archived evidence and current-version experiments must be separated |
| Reproduction gap | Latest local ablation/sweep jobs finished with errors | Inspect individual health, coverage, and score validity before using their results; saved SQL can remain scoreable despite failed model calls |
| Provenance gap | Working-tree Chery-SQL revisions are newer than the committed export | Preserve these changes and their ledgers; choose and hash the exact paper gold before publishing result tables |
| Metric limitation | CSpider qid472 exceeds the default 100,000-row evaluation cap for the candidate | Separate re-evaluation at 1,000,000 rows covers all 1,034 questions; disclose this execution setting |
| Gold limitation | Spider-DK official qid76 has a syntax error; BIRD PostgreSQL Chery qid420 has a numeric conversion error | Keep gold versions and exclusion denominators explicit; never silently change references to improve scores |
| Case limitation | Recorded qid885 replay has no join-only intermediate proposal | The constructed demo illustrates the loop; do not present that intermediate as a historical model output |
| Case limitation | SalesFlow snapshots are private | Public constructed examples establish an error pattern, not production repair effectiveness |

The reviewed manuscript's main comparison reports 88.30% Spider and 61.80% BIRD SQLite Chery EX. Earlier fresh local inventories report different values. This audit does not certify those paper values as newly reproduced or select a run by its accuracy. Reconciliation requires matching candidate, gold, implementation, endpoint, settings, and run identity.

## Reader path

1. Start with the README example and `prove demo` to understand linked repairs and acceptance.
2. Read `docs/method.md` for contracts and module responsibilities.
3. Prepare publisher databases using `data/README.md`; run the independent data checks.
4. Use category pipelines under `experiments/`; inspect the printed plan before execution.
5. Read health, expected/completed counts, and per-gold reports together. Completion is not validity.
6. Inspect selected construction references in `trajectories/chery_sql/` separately from newly generated trajectories.

No directory moves or deletions are needed to improve this reader path. Raw revision archives, runtime logs, private configurations, and historical workbooks should not become top-level navigation. Structural clarity does not establish semantic correctness, data quality, licensing, or full paper reproduction.
