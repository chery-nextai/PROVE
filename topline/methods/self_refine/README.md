# Self-Refine SQL adaptation

A fixed-candidate SQL adaptation of [Self-Refine](https://github.com/madaan/self-refine), not an official SQL-specific implementation or a reproduction of the original paper scores. The upstream project provides examples for other tasks.

`repair.py` implements feedback and revision contracts. The unchanged upstream readability example is preserved for reference with its Apache-2.0 license; it is not executed here. Exact source identities and adaptation details are in `provenance.json`.

```python
from topline.methods.self_refine import repair
result = repair(item, database, client, max_rounds=3)
```

Inputs contain only qid, db_id, question, candidate_sql and optional textual context. Gold and correctness labels are prohibited. The loop executes the current query, reads schema, requests feedback, then stops on KEEP or generates a revision. Executable revisions update the candidate; failures preserve the most recent executable candidate. Feedback and failed attempts remain available to later rounds.

This adaptation uses SQL-specific prompts and structured JSON rather than upstream free-text task prompts. Fixed candidates replace initial generation. KEEP is a task-specific stopping contract, and execution-gated delivery is an added SQL safeguard, not semantic certification. It has no independent semantic auditor, adaptive probes or PROVE controller. `verified_units` remains zero.

Requests and schema/query access use the shared task budgets, including retries. Test without a model account:

```bash
python -m pytest topline/tests/test_self_refine.py -q
```
