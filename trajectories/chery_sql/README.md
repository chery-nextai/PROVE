# Chery-SQL construction trajectories

Recorded Qwen38-27B repair runs used as reference material for constructing Chery-SQL. Original questions, SQL, observations, model responses and recorded version labels are preserved, including Chinese benchmark content and failed cases.

| Dataset | Cases | Records with trace | Records with model log |
| --- | ---: | ---: | ---: |
| [Spider](spider/Qwen38-27B/cases.jsonl) | 1,034 | 1,032 | 1,032 |
| [CSpider](cspider/Qwen38-27B/cases.jsonl) | 1,034 | 1,031 | 1,031 |
| [Spider-DK](spider-dk/Qwen38-27B/cases.jsonl) | 535 | 533 | 533 |
| [Spider-realistic](spider-realistic/Qwen38-27B/cases.jsonl) | 508 | 506 | 506 |
| [Spider-Syn](spider-syn/Qwen38-27B/cases.jsonl) | 1,034 | 1,031 | 1,031 |

Each JSONL line is one case. Start with `qid`, `question` and `candidate_sql`; read `trace`, `diagnosis` and `model_log`, then `final_sql` and `status`. Empty logs remain empty; missing events are not reconstructed. Logs contain observable requests and responses, not hidden model reasoning.

Each dataset manifest records settings, SHA-256, status counts and alignment with the reviewed workbook. All 4,145 cases match the workbook's question, candidate SQL and final SQL after trimming surrounding whitespace. Trajectory files are byte-identical copies of the source run files.

These runs are construction references, not the final human-reviewed Chery-SQL labels. Final references are in [evaluation/gold_sql/chery_sql](../../evaluation/gold_sql/chery_sql/). The recorded controller version differs from the current PROVE implementation; do not interpret these files as fresh current-version benchmark results. Do not feed reference answers or adjudications into online repair.

No database binary or model credential is included. Reading the files requires no model account or rerun. Runtime smoke outputs and other model sizes remain local.
