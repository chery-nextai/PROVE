# Verification and release status

Status date: 2026-11-27. The repository is a standalone extraction with category pipelines for comparison, generalization, ablation and efficiency. Publication has not occurred. This page separates local tests, real service smoke checks and historical evidence.

## What has been checked

- The prepared local environment passed 142 tests across `tests` and `topline/tests` before release cleanup. Portable and database-dependent tests are now separated by the `integration` marker; missing publisher databases produce explicit skips rather than being mistaken for successful integration checks. See [tests](../tests/README.md).
- Historical Spider qid885 replays recorded responses through the actual controller and local SQL execution. The constructed demo separately exercises join-only rejection and linked join/count repair; it is not the historical intermediate sequence.
- Real native-service smoke checks on 2026-11-26 covered BIRD MySQL/PostgreSQL with the configured 27B/14B/9B model profiles and pre/post database fingerprints. See [native database status](native-databases.md). These are one-question technical checks, not full benchmark reproduction.
- Some later BIRD SQLite ablation/resource smoke cells recorded transport failures. Those failures are retained in the dated [local smoke reports](temp/efficiency-pipeline-smoke-20261127.md), not reported as successful model runs.
- Historical archive verification checked 26 prediction files, 30 score files, 24 generalization values, 33 repeated groups and 9,204 resource records. The archive is optional local migration evidence under `temp_cover/`, excluded from public release. It is not a prerequisite for running PROVE.

Local prepared data and cached resources can hide first-install problems. Release validation must also exercise a copy containing only public files, without publisher databases. Test success does not establish fresh inference accuracy or complete paper-result reproduction.

## Release cleanup validation (2026-11-27)

- Prepared checkout: **142 passed** across `tests` and `topline/tests`.
- Public-file copy without database binaries: **123 passed, 19 skipped**, with database preparation reasons. This reused the existing Python dependencies; it is not a claim of a fresh dependency installation.
- Source distribution and wheel both built successfully. Archive inspection confirmed exclusion of SalesFlow, manuscript working copies, `temp_cover` and database binaries. The source distribution includes the test and script guides.
- An extracted wheel ran the offline demo from a temporary directory, imported its own packaged `prove`, returned `verified` and made zero model-network requests. This used existing dependencies rather than downloading a clean environment.
- Generated package metadata was removed after validation; original business and manuscript files remain local and ignored. Licensing blockers below remain unresolved.

## Publication scope

Git and source distributions exclude local SalesFlow source snapshots, manuscript working copies, database binaries, runtime outputs, model caches and `temp_cover/`. Only the public-paper placeholder README remains under `docs/paper/`. The core wheel supplies the `prove` package; paper pipelines, tests, registry data and auxiliary tools are source-checkout workflows.

Third-party notices and pinned provenance are retained. Pattern-based credential scanning is limited and cannot establish redistribution rights. Old JSON records under `provenance/` describe dated checks; they are not current certification of every file in the working tree.

## Outstanding release decisions

1. The owner deferred the project license. `LICENSE` currently grants no project-wide open-source license.
2. MapleDoctor/MapleRepair-derived files have unresolved redistribution terms. Resolve permission or choose a separately fetched, legally reviewed distribution approach before public publication; a project-wide license cannot override upstream terms.
3. Confirm redistribution terms for frozen predictions and derived Chery-SQL exports. Do not describe all exports as fully human-finalized where fallbacks are explicitly recorded.
4. Confirm final paper metadata and public links. Large optional historical ledgers and workbooks require real download locations; none is invented here.
5. Resolve the documented paper/runtime probe-limit distinction (200 claimed rows versus 20,000 execution bound and five preview rows) and the historical P50 rounding difference before claiming exact reproduction. See [experiment boundaries](../experiments/README.md).
6. Historical source-preservation records contain an unexplained COVER README baseline difference; no user work was reverted. This prevents a claim that the entire original tree remained byte-identical, while recorded protected core/run hashes matched at that check.

No GitHub push or remote-account action is part of this local cleanup. Structural clarity and passing tests do not prove paper validity, complete reproducibility or publication rights.
