# MapleDoctor: fixed-candidate, budgeted adaptation

This directory implements the MapleDoctor paper's single-pass rule/LLM repair
pipeline (the artifact calls its Python module MapleRepair). It is one baseline,
not two. It does not invoke PROVE's proposal or semantic-review controller.

## What is and is not reproduced

The retained flow is syntax rules → optional LLM rewrite → executable check →
logic rules → convention rules → suspicious-result hints → output alignment →
optional LLM rewrite. The final trigger is deliberately not followed by PROVE's
semantic acceptance review. Twelve deterministic repair components, the
suspicion component and three aligners are visible in `adapter.MapleRepair`.

This is **budgeted method adaptation**, not a claim to reproduce the published
scores or an unmodified native artifact. The upstream artifact uses sqlglot
25.21.1, schema descriptions/value caches and Qdrant; this integration uses the
PROVE-installed sqlglot, declared SQLite schema facts, bounded read-only queries
and the shared model interface. The LLM receives exactly one user message with the upstream prompt scaffold,
without a system message or JSON contract. The upstream fenced-SQL extractor is
retained: unfenced responses fail extraction rather than receiving invented fences.
Shared transport retries are bounded by the comparison budget.
The schema description rendering is different from the original artifact's
sampled dataset metadata. These differences must be named in comparison tables.

The local historical implementation disabled value vectors. **That disabling is
not retained.** Without an explicit provider, `repair` fails before inference.
`QdrantRetrieval` requires each eligible value collection, its expected point
count and exact document-value set. Missing indexes are not interpreted as zero
semantic matches. Mock retrieval exists only in offline tests.

The relevant live call is `convention.Inconsistent_Condition_Repairer.repair` →
`support.MapleDB.val_vec_query`: it supplies semantic recommendations for missing
string values (similarity threshold 0.9). The artifact's column-hallucination
route returns `False` before dispatch, so column-description vector retrieval is
unreachable in this retained route. We do not invent an extra reachable rule.

## Files

- `adapter.py`: original stage order, LLM trigger points, top-level output.
- `syntax.py`, `no_such_column.py`: syntax diagnosis/repair.
- `logic.py`, `convention.py`: deterministic rules and database probes.
- `prompts.py`: retained prompt components.
- `support.py`: SQL representation, schema facts and value mining.
- `retrieval.py`: strict injectable vector provider and per-case query counter.
- `prepare.py`: dry-run/setup command for isolated value indexes.
- `provenance.json`, `NOTICE.md`: derivation hashes and publication limitations.

## Resource preparation

Risks: setup scans local SQLite contents, may consume substantial RAM, and with
`--apply` writes new collections using a separately validated local embedding cache. It does not
change SQLite. Use a NEW Qdrant instance/storage, not a previously running COVER
service. The documented upstream stack is Qdrant server v1.11.1,
qdrant-client 1.11.1 and fastembed 0.3.6; see `requirements-retrieval.txt`. Those
older packages may require a separate Python 3.10/3.11 environment. No dependency
or service is installed/started automatically by importing this package.

Upstream `QdrantFastembedMixin.DEFAULT_EMBEDDING_MODEL` at client v1.11.1 is
**BAAI/bge-small-en**. The artifact does not override it. Do not silently replace
it with `BAAI/bge-small-en-v1.5`; the model alias/version is part of provenance.
FastEmbed 0.3.6 resolves it to
https://storage.googleapis.com/qdrant-fastembed/BAAI-bge-small-en.tar.gz
(384 dimensions, `model_optimized.onnx`). This is an additional download, not
repository content. Availability and exact downloaded artifact checksums must be recorded
by the actual preparation run before claiming native resource parity.

Read-only setup preview, run from the PROVE root after installing PROVE:

```bash
python -m topline.methods.maple.prepare \
  --database data/spider/database/network_1/network_1.sqlite \
  --db-id network_1 --dataset SPIDER \
  --output outputs/maple-network-preview.json
```

Success: `applied: false`, `database_unchanged: true`, with collection names,
counts, corpus hashes and setup queries. This command makes no vector/LLM calls.

The original GCS model URL currently returns 403. Follow [export_onnx.md](export_onnx.md) to export the pinned official original (not v1.5) weights to a validated FP32 ONNX cache. This is a local re-export, not byte-identical recovery of the missing GCS archive. Setup and runtime validate all cache files before FastEmbed is allowed to load; conflicting process-global model caches are rejected.

Build all Spider indexes from the PROVE root:

```sh
topline/.cache/maple-venv/bin/python -m topline.methods.maple.prepare_matrix \
  --datasets spider --path topline/.cache/maple-spider-qdrant-v2 \
  --model-cache topline/.cache/fastembed-reexport-v2 \
  --output topline/outputs/maple-spider-setup-v2
```

Success: health.json has `status: validated`, all database hashes are unchanged, and each eligible collection has the exact expected documents, count, 384-dimensional named vector and cosine distance. Use `--datasets bird-sqlite` with a separate index/output directory for BIRD. Setup defaults here are 1,000,000 rows and 30 seconds; use the same limits in runtime options. Task query limits remain unchanged.

The index is bound to the embedding export and dependency versions before the first vector is written. Each database is bound to its SQLite hash, mining implementation and setup limits. Existing nonempty indexes without provenance are rejected. Equal count/document text alone cannot establish which embedding produced the vectors. A failed partial collection is not replaced automatically; inspect it and use a new isolated directory. Reusing an identical preparation output rechecks complete collections and refuses identity changes. SQLite failures, including setup timeouts, block preparation rather than silently omitting columns.

Single-database `prepare --apply` requires local `--path` and an explicitly prepared `--model-cache`; the legacy remote URL route is not qualified for the new provenance checks. Do not open a local Qdrant directory from multiple processes. Applied manifests record hashes and setup work; `.cache` and `outputs` stay outside Git. Historical prebuilt upstream Google Drive cache links are not used; untrusted pickle caches are never loaded.

All repair-time probes/executability checks use the current task's bounded
`Database`; retries use the shared model budget. Rules and mutable SQL objects
are recreated per task. A ContextVar registry prevents same-db concurrent tasks
from borrowing another task's client/query budget. Only deep-copied setup facts
are shared.

Setup schema/value mining is a separate one-time cost with query SQL, counts,
seconds and source database hashes; it does not consume a task's 30-query budget.
The benchmark report must expose this setup cost separately. `setup_db_calls`,
`setup_seconds` and `setup_log` are zero/empty on tasks reusing cached facts;
`preflight` records the actual one-time work before tasks. Vector retrieval
requests have their own `retrieval_calls` field and are not LLM calls. They must
be included as additional retrieval cost rather than misreported as free work.
Bounded setup failure is not silently accepted as a complete database snapshot.
Setup defaults are independently 100,000 rows and 30 seconds per query; change
`database_adapter.maple_setup_row_limit` / `maple_setup_timeout` explicitly when
preparing/preflighting and record them. Task query bounds remain unchanged.

Gold SQL and origin-correctness flags are always absent from online repair. The
artifact's optional gold accounting is disabled. Evaluation uses the same frozen
external scorer as the other baselines.

## Native/full qualification

The reference native command remains the upstream artifact's `main.py` entry,
with its own dataset metadata, sampled resources, schema/value caches, vector
resources, original dependency pins and model configuration. That path must be
checked in an isolated downloaded artifact/environment; this package does not
fabricate its availability. Replacing its initial SQL by the shared candidates,
removing online gold bookkeeping, swapping backbone models and imposing budgets
are adaptations and require explicit reporting.

Current status: local FP32 re-export is numerically verified against official weights, and real local Qdrant resources have passed validation across all 31 databases. Both 20-question Spider and 22-question BIRD smoke runs completed without service/budget failures. Native artifact end-to-end parity and original GCS byte equivalence are **not claimed**. The parent
experiment preflight must block a full-qualified run until resources and the
stated interface differences have been audited. Do not label this directory's
output simply “official MapleDoctor reproduction.”

## Read-only sizing evidence

`resources-planning.json` records all 31 independent database hashes before/after
preview. Spider needs approximately 24,865 value documents across 20 databases.
BIRD needs approximately 502,622 across 11 databases. At the default 100,000-row
setup bound, card_games and codebase_community explicitly fail orderability
scanning; all other setup previews succeed. Scalar-only document estimates
complete for every database. No embeddings or vector/LLM calls were made.

## Fixed official source audit

The verified official revision is `3f6d891b43268b23d5782603e19504177097e743`.
`upstream-audit.json` records every official Python source hash, the pinned archive
hash, verification route and precise inherited local patches. GitHub API returned
403; the official codeload archive supplied its commit through the global PAX
comment, and a second download by that SHA matched every source payload.

The audit found and restored the missing final no-such-column unalias check.
The inherited regex NLP patch has been removed. Date/time/number recognition now
uses the official spaCy `en_core_web_sm` entities DATE/TIME/CARDINAL.
`check_nlp_resources()` is the public preflight hook: it loads the model lazily
and raises `SetupUnavailable` if spaCy, the model or its required NER labels are
missing. Every setup entry (including cached setup and prepare) calls this hook.
No automatic downloads or production fallback are provided. Offline tests inject
a synthetic classifier explicitly. Install the official pins from
`requirements-retrieval.txt` in a supported isolated Python environment; the
original pins are spaCy 3.7.6 and model 3.7.1, not guaranteed on Python 3.14.

ORDER BY alias detection still accepts Literal nodes instead of raising as a
sqlglot compatibility adaptation; this can add an alignment hint where the native
artifact fails. Native end-to-end parity remains unverified. The official
archive contains no explicit LICENSE/COPYING file; redistribution remains pending.
