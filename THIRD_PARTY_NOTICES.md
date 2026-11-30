# Third-party materials

Institutional review of the PROVE-authored code license is pending. This file does not replace the original licenses or establish rights absent from a source.

| Material | Preserved source and terms |
| --- | --- |
| Spider evaluation helpers | `src/prove/evaluation/vendor/LICENSE`, `spider/LICENSE`, `README.md`, `source.json` |
| BIRD execution comparison | `src/prove/evaluation/vendor/bird/source.json` and README; upstream source retained |
| Released DAIL-SQL candidates | `evaluation/candidate_sql/licenses/dail-sql-LICENSE.txt`; per-benchmark manifest records the actual candidate source |
| DeepEye-SQL candidate lineage | `evaluation/candidate_sql/licenses/deepeye-sql-LICENSE`; current target-dialect candidates are supplied DeepEye-SQL reproduction predictions; historical translated inputs remain solely for archived experiment verification |
| Spider/CSpider/variants/BIRD | Publisher links, pinned versions and known license status in `data/manifests/sources.json`; original database terms also apply |
| TS-SQL corrections | Original pinned source recorded in the data registry and extraction provenance |
| Chery-SQL | Decision exports are derived evaluation SQL; provenance is separate from the pending project code license |

The smaller reproduced DAIL/DeepEye candidates are provided for reproducibility with provenance. A project's code license is not by itself proof of every prediction artifact's redistribution terms. Final public release must confirm artifact redistribution where source terms are incomplete. No missing license is silently converted to permissive licensing.

Original vendored scoring source is preserved. Adapter namespace changes and extracted source hashes are recorded in `docs/provenance/`.


## Topline comparison materials

`topline/methods/self_refine/upstream` preserves the Apache-2.0 licensed upstream reference; `topline/methods/pv_sql/upstream` preserves its MIT license. The SQL-task and fixed-candidate adaptations are explicitly documented separately from native methods. MapleDoctor/MapleRepair source licensing remains UNKNOWN in the inspected artifact, so public redistribution of derived files requires resolution before publication. Source hashes, revisions and local changes are in the corresponding method directories; no project-wide license overrides third-party terms.
