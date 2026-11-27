# PV-SQL: fixed-candidate comparison

This directory contains the official MIT-licensed source at commit
`9f2bcd9a16ec1029649222851bd9e08a2af3e2c6`, together with an independent
adapter for the paper's frozen-candidate repair comparison. See
[source.json](source.json) for the exact SHA-256 of every preserved upstream
file. The reference source is unchanged; `adapter.py` and `environment.py` are
separate adaptations. This is **not a reproduction of the native complete
Probe → Generate → Verify/Repair pipeline**.

## Reading order

1. `upstream/pvsql/pv_sql.py`: the original prompts, grounding, question-pattern
   extraction, verification rules and repair loop.
2. `adapter.py`: the fixed-candidate entry and result accounting.
3. `environment.py`: the counted, read-only SQLite boundary.
4. `../../tests/test_pv_sql.py`: upstream differential tests and resource checks.

## What changes and what stays

- Preserve the original `_ground` (up to five model calls), including JSON-text
  parsing, relevant-column hints, literal mappings and model-requested probes.
  The supplied SQL is not added to grounding prompts.
- Preserve `_extract_constraints`, `_violations`, `_maybe_limit_one`, all
  error-specific repair prompts, schema/FK context, and recent repair history.
- Omit **only stage 2's initial generation call**; start the verification/repair
  loop from the frozen external candidate instead. Do not call DAIL-SQL or
  DeepEye-SQL again.
- Grounding originally primarily informs generation. In this adaptation it still
  informs repairs through relevant columns and value mappings. The original
  repair prompt does **not** contain the raw probe observation list. We do not
  add that information: doing so would be a new variant. Generation-only
  relevant-column value sampling is also omitted with the generation stage.
- The repair-attempt cap follows the shared `max_rounds` (default three).
  `max_probes` defaults to the upstream value of five, not a tuned value chosen
  after observing evaluation outcomes. Optional `make_repair(max_probes=...)`
  changes must be recorded in run identity.
- The shared model-call cap counts all grounding calls and physical retries.
  With a six-call cap, five grounding calls can leave only one repair call.
  This is a real budget interaction, not a reason to silently reduce probing or
  exempt model requests. Native-budget results would be a separate protocol.
- No PROVE requirement extraction, semantic reviewer, per-change checks or
  accepted-checkpoint policy is added. A final repair returned on the last
  allowed attempt can remain **unvalidated**, exactly as in upstream. Report
  `pv_validation_passed`, `pv_final_issues` and `pv_repair_history`; do not call
  them ground-truth correctness. `verified_units` is always zero.
- When a shared resource limit or model service error interrupts a call, retain
  the latest SQL actually returned before that interruption and log the reason.
  Do not silently rerun failed tasks or substitute an offline label.

## Database and transport contract

The injected model callable sends the **original system/user messages as text**,
without PROVE's JSON schema or a new prompt wrapper. The shared transport binds
model identity, output length, non-thinking mode, request timeout and physical
retry accounting. Upstream's provider-specific `llm.py` is retained for provenance
but not imported for the comparison. No API key is stored in this directory.

The source `DatabaseEnv` is implemented over a per-task PROVE database object:

- ordinary SELECT probes/verification use `db.execute`, including read-query
  validation, execution timeout, row limit, per-case cache and request count;
- a complete metadata snapshot is one charged interface request, including its
  internal table/FK PRAGMAs; this follows the common schema-request abstraction
  rather than charging one call for each internal PRAGMA. In the shared runner,
  a real `db.schema()` is executed once for every non-unchanged method and marks
  `db.topline_metadata_precharged=True`; the PV-specific PRAGMAs are internal
  steps of that same interface request, not a second charged request. Standalone
  `repair()` without that wrapper charges one snapshot itself. This new
  comparison protocol does not change historical paper resource measurements;
- each uncached `EXPLAIN QUERY PLAN` is one charged request, under the same
  counter and timeout, with a read-query guard and a read-only connection;
- metadata/EXPLAIN caches are per task. A cache hit does not consume a physical
  request and increments the same cache-hit counter. No cache borrows another
  task's database object or budget.

SQLite only. The adapter does not translate SQL or claim MySQL/PostgreSQL
support. Local BIRD evidence is passed as the source's `evidence` string; gold,
labels and difficulty are rejected as repair input/context.

## Offline verification

From the PROVE repository root, after installing the project and test extras:

```bash
python -m pytest -q topline/tests/test_pv_sql.py
```

Success: all tests pass without any network/model request. Differential tests
invoke the unchanged **full upstream pipeline** with the same initial candidate
as its recorded generation response. After removing that generation call, all
remaining grounding/repair messages, final SQL, repair histories, issue lists
and attempt counts must match the adapter. Tests include valid candidates,
static violations, schema errors, repeated unchanged repairs, the final
unvalidated repair, probing, budget exhaustion, cache accounting, quoting and
read-only rejection.

## Native upstream entry (separate experiment)

For a native-pipeline comparison, the preserved source exposes:

```python
from topline.methods.pv_sql.upstream.pvsql import PVSQL

result = PVSQL(db=your_environment, llm=your_counted_text_callable,
               max_probes=5, max_repairs=3).run_with_trace(question, evidence=evidence)
```

This runs generation and therefore does **not** accept the external candidate.
Use a new method/protocol identity, count generation as cost, and do not present
that result as an equivalent frozen-candidate repair experiment. The provider
adapter in the upstream snapshot needs its own optional dependencies; the
fixed-candidate comparison does not need OpenAI SDK or tenacity.

The tests verify control-flow/source parity on fixtures. They do not establish
that the method's regex constraints are correct for every question or that its
native published results have been reproduced.
