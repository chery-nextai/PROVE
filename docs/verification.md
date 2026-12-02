# Verification and release scope

## Checks

Run from a source checkout:

```bash
python -m pytest tests topline/tests -m "not integration" -q
python -m pytest tests topline/tests -q -rs
python -m build
```

Success: tests pass, database-dependent checks either run or explicitly skip with preparation reasons, and source/wheel builds complete. A skip is not a passed integration check. Tests do not call live models. An existing dependency environment is not a clean-install test.

Use the experiment pipelines for live smoke checks and full runs. Reports distinguish model health, scoring validity and benchmark coverage. A successful smoke check establishes neither full benchmark accuracy nor complete paper reproduction. Source-checkout pipelines and data registries are separate from the core wheel.

## Included materials

Code, English project documentation, frozen benchmark inputs, evaluation references and selected trajectories are maintained in the private repository. Original experimental text, including Chinese CSpider questions and recorded model responses, is preserved. Large databases use publisher download instructions; model caches, runtime outputs, private business snapshots and manuscript working copies are excluded. Third-party source identities and license notices remain authoritative.

## Before public release

- Complete institutional license review; the current LICENSE is an internal review notice and grants no project-wide open-source license.
- Resolve MapleDoctor/MapleRepair-derived redistribution terms and confirm frozen prediction/derived-data terms. Project licensing does not override third-party rights.
- Manuscript title and authors are recorded in CITATION.cff; a public paper archive URL and publication identifiers remain unavailable.
- The reviewed final manuscript now states the 20,000-row execution bound and five-row preview. See paper-alignment.md for remaining protocol gaps.
- Resolve the resource-table P50 display difference: recomputation yields 17.65 seconds while the manuscript displays 17.66. Preserve measurements rather than adjusting them to force agreement.

Passing tests does not establish publication rights or complete scientific reproduction. See [third-party notices](../THIRD_PARTY_NOTICES.md) and [reproduction boundaries](reproduction.md).
