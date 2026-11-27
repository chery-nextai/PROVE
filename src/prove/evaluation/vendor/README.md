# Evaluation sources

Pinned source identities and hashes are recorded in each `source.json`. Preserved license files remain authoritative for their respective materials.

| Source | Revision | Used functions |
| --- | --- | --- |
| taoyds/test-suite-sql-eval | `e97acc546ecbee8fa27fa8dbf025ef61493a876c` | `exec_eval.py::eval_exec_match`, `parse.py` |
| bird-bench/mini_dev | `abd11b6db92a1c9f809b32f7564c7c71b34d67f0` | `evaluation_ex.py::calculate_ex/execute_model` |

`spider_metrics.py` extracts official difficulty helpers; it uses the original parsed annotation rather than reclassifying replacement gold.

Adapters in `evaluation/official.py` isolate imports and inject bounded read-only database I/O without changing comparison functions. Spider retains preprocessing, default DISTINCT removal, ordering checks, column permutations and multiset semantics. Value plugging is disabled; database lists are explicitly frozen. Single-database results are not the full multi-database test-suite metric.

BIRD uses set comparison of typed tuples: column order matters, row order and multiplicity do not. Only required functions are loaded to avoid unnecessary native-driver imports. Gold is pre-executed and cached. Execution adaptation does not reproduce VES timing.

SQLite connections use read-only/immutable access, authorization checks and VM timeouts. Gold errors and infrastructure failures are unscoreable, not silently dropped. Prediction failures count as wrong. Optional result limits mark incomplete verification rather than false predictions. Input/database hashes and coverage are recorded in evaluation manifests. Upstream README relative links may refer to files outside the preserved subset.
