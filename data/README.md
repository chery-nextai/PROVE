# Benchmark data

The repository contains normalized task inputs for eight benchmarks, frozen candidate SQL, separate evaluation gold, and per-file database manifests. Large databases are local preparation outputs and are ignored by Git.

| Benchmark | Tasks | Required database release |
| --- | ---: | --- |
| Spider | 1,034 | Spider SQLite databases |
| CSpider | 1,034 | CSpider SQLite databases |
| Spider-Syn | 1,034 | Matching Spider SQLite databases |
| Spider-realistic | 508 | Matching Spider SQLite databases |
| Spider-DK | 535 | Manifest-selected DK overlays and Spider fallbacks |
| BIRD SQLite | 500 | Pinned Mini-Dev SQLite database files |
| BIRD MySQL | 500 | Pinned MySQL seeds and a separately prepared service |
| BIRD PostgreSQL | 500 | Pinned PostgreSQL seeds and a separately prepared service |

## GitHub storage policy

Upload only the small task JSONL files, manifests and this guide (about 1.43 MB in the current snapshot). Do not upload SQLite binaries, native seed dumps, downloaded image layers or model/index caches. These remain local; publisher download links, pinned identities and import/check commands below are the supported preparation route. Keeping small tasks and manifests in Git is necessary for standalone runs.

## Download sources

Publisher links and pinned revisions are recorded in `manifests/sources.json`. In particular:

- [Spider publisher](https://yale-lily.github.io/spider), [Spider download](https://drive.google.com/file/d/1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J/view).
- [CSpider publisher](https://taolusi.github.io/CSpider-explorer/), [CSpider download](https://drive.google.com/uc?id=1ecF1YUhbvFgN6lXzzIQeEwdiuhWj_o32).
- [Spider-Syn pinned source](https://codeload.github.com/ygan/Spider-Syn/zip/0b996a57b7e329c14c300a8fb13661da128a9ddc).
- [Spider-realistic publisher](https://zenodo.org/records/5205322).
- [Spider-DK pinned source](https://codeload.github.com/ygan/Spider-DK/zip/5e16fa1f8cdbb401f3b55d2afb5a7c7435360590).
- [BIRD Mini-Dev pinned revision](https://huggingface.co/datasets/birdsql/bird_mini_dev/tree/5b256b5a9c17478f06ed6912612e9a14d17065c8).
- [TS-SQL pinned corrections](https://codeload.github.com/prosperhitfz/TS-SQL/zip/7d3508bfa57f9fd72f1c1f1833033e9eb813c506).

The Spider and pinned BIRD landing pages were accessible during preparation; complete large-file download availability was not re-certified. Drive quota limits can prevent fetching a matching Spider archive. Existing local snapshot identity, not a claim to be the newest upstream release, is frozen in the manifests. The importer rejects unmatched versions.

## Prepare from an extracted release

Downloads and extraction require disk space. Import writes independent copies into this repository and never moves or modifies source files:

```bash
prove prepare-data --dataset spider --from /path/to/extracted-spider
prove check-data --dataset spider --deep
```

Success: `ready: true`; each database matches its expected SHA-256. A publisher root, `database/<db_id>/<db_id>.sqlite`, and nested release roots are supported. For DK, supply a root containing the required overlay and fallback files; run again with a second source directory if a publisher distributes them separately. Completed verified files are reused, never overwritten.

## Download pinned BIRD databases

The pinned annotation repository does not contain the native database directory used in this experiment. Original database files/seeds were extracted from publisher-linked Docker image layers. `bird.lock.json` records image tags, manifest/layer digests and named archive members. No containers need to run to download them.

```bash
python scripts/download_bird_databases.py --dialect sqlite --list
python scripts/download_bird_databases.py --dialect sqlite
prove check-data --dataset bird-sqlite --deep
```

Success: eleven matching files and `ready: true`. Replace `sqlite` with `mysql` or `postgresql` to download the native seeds. `--list` performs no network access. Downloading layers uses public registry network access and disk space, but never imports SQL or starts a service.

Native `check-data` readiness means **seed files are ready**, not that a database service is running. See [native databases](../docs/native-databases.md) before inference. Translation code is not included. As of 2026-11-26, the MySQL/PostgreSQL candidates come from the supplied independent DeepEye-SQL target-dialect predictions, replacing the previous SQLite translations. See [candidate provenance](../evaluation/candidate_sql/README.md). Archived native repair results still bind to the old inputs and do not describe these replacement candidates.

## Input isolation and IDs

`data/<dataset>/tasks.jsonl` contains only task fields; `evaluation/candidate_sql/<dataset>.jsonl` holds SQL. Official gold is under `evaluation/gold_sql/official_sql`, TS-SQL is under `evaluation/gold_sql/ts_sql`, and Chery-SQL is under `evaluation/gold_sql/chery_sql`. Row-based internal `qid` is stable; source IDs are kept in evaluation records and provenance. Variant question fields are normalized explicitly. Counts alone are not treated as evidence of alignment.

Task/candidate integrity is always checked against the manifest by `check-data`. `--deep` additionally hashes database bytes. No data is silently substituted when a release or database is missing.
