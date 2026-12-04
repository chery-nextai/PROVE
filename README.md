<p align="center"><img src="assets/readme/prove-nextai-logo.svg" alt="PROVE and CHERY NEXTAI. From evidence to better SQL." width="100%"></p>

<h1 align="center">PROVE</h1>
<p align="center"><strong>Progressive Repair of Text-to-SQL with On-Demand, Verifiable Evidence</strong></p>
<p align="center"><a href="https://github.com/simon-xu-dev">Weifeng Xu</a> · <a href="https://github.com/chery-nextai">Shiqi Fan</a> · <a href="https://github.com/chery-nextai">Hai Liu</a> · <a href="https://github.com/chery-nextai">Hanling Yi</a> · <a href="https://github.com/chery-nextai">Changwang Zhang</a> · <a href="https://github.com/chery-nextai">Chuang Dai</a><br>NEXTAI Research Institute, Chery Group</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#news">News</a> · <a href="#motivation">Motivation</a> · <a href="#method">Method</a> · <a href="#chery-sql">Chery-SQL</a> · <a href="#results">Results</a> · <a href="#quickstart">Quickstart</a> · <a href="#experiments">Experiments</a></p>

<a id="overview"></a>
## Overview

LLM-generated SQL can execute successfully yet fail to answer the question correctly, as documented in [SQLens](https://arxiv.org/abs/2506.04494). **PROVE progressively repairs candidate SQL using question requirements and on-demand database evidence, within shared per-question call budgets.**

<p align="center"><a href="assets/readme/prove-concept.png"><img src="assets/readme/prove-concept.png" alt="PROVE uses question requirements and database evidence to progressively repair generated SQL. Chery-SQL combines anonymous model assessment and human review across five Spider-family datasets and three BIRD dialects; gold SQL is used only for evaluation." width="100%"></a></p>

Key contributions:

- **PROVE:** progressive SQL repair guided by question requirements and on-demand evidence, within shared per-question budgets.
- **Chery-SQL:** human-reviewed gold SQL and review records for the Spider family and BIRD Mini-Dev.
- **Evaluation across eight settings:** datasets, languages, SQL dialects, and 9B/14B/27B repair models, plus two offline SalesFlow cases.

<a id="news"></a>
## News

- **2026-12** — This repository contains the PROVE implementation, experiment pipelines, Chery-SQL gold SQL and review materials. Start with the [method](#method), [results](#results), or [offline demo](#quickstart).

<a id="motivation"></a>
## Why repair?

**Knowing that SQL runs does not tell us what needs repair.** Diagnosis must check the question’s requirements, and review must assess whether a change fixes the defect while preserving the rest of the answer.

<p align="center"><a href="assets/readme/motivation.png"><img src="assets/readme/motivation.png" alt="Paper Fig. 1: executable SQL misses two students; evidence guides a linked join-and-count repair, which also exposes errors in official and TS-SQL gold." width="100%"></a></p>

The evaluation reference needs the same scrutiny: an incorrect gold query can penalize a valid repair. This motivates Chery-SQL alongside the repair framework.

<details>
<summary><strong>Explore this repair</strong></summary>

[Recorded Spider qid 885](trajectories/spider_885/) · [Try the offline demo](#quickstart)

The join-only query is an explanatory counterexample, not a recorded intermediate proposal.

</details>

<a id="method"></a>
## Method

**Start from the question, investigate uncertainty, and review the complete change.** PROVE separates these responsibilities so that diagnosis and review share explicit requirements and accumulated database observations.

<p align="center"><a href="assets/readme/framework.png"><img src="assets/readme/framework.png" alt="Paper Fig. 2: Task Grounding, Progressive Evidence-Guided Proposal, and SQL Proposal Review; accepted SQL can enter another repair cycle within shared budgets." width="100%"></a></p>

| Design | Why it matters |
| --- | --- |
| **Task Grounding** | Requirements omitted by the candidate SQL must still guide repair. They are extracted before the model sees the candidate or schema. |
| **Progressive Evidence-Guided Proposal** | Different uncertainties need different observations. The model chooses what to inspect rather than relying only on initial execution feedback. |
| **SQL Proposal Review** | SQL edits can interact. A separate review call assesses the complete change against the requirements and evidence. |

An accepted edit need not finish the task. PROVE can continue from it while budget remains, preserving the latest accepted SQL if a later attempt fails.

The default per-question limits are **6 LLM calls, 30 database calls, and 3 proposal attempts**. [Explore the implementation](docs/method.md)

<a id="chery-sql"></a>
## Chery-SQL

**Better SQL needs trustworthy evaluation references.** Chery-SQL provides human-reviewed gold SQL for the Spider family and BIRD Mini-Dev, while preserving the original questions and databases.

<p align="center"><a href="assets/readme/chery-construction.png"><img src="assets/readme/chery-construction.png" alt="Paper Fig. 3: anonymous model-assisted SQL assessment followed by human review and release of Chery-SQL gold SQL and review records." width="620"></a></p>

**Inspect annotation decisions and their supporting evidence.** The release includes gold queries, review records, and construction-reference trajectories, so readers can examine how an annotation was retained or corrected.

[Browse gold SQL](evaluation/gold_sql/chery_sql/README.md) · [Explore review trajectories](trajectories/chery_sql/README.md)

<p align="center"><a href="assets/readme/chery-curation.png"><img src="assets/readme/chery-curation.png" alt="Workbook audit of Chery-SQL coverage and selected SQL text differences across eight settings." width="100%"></a></p>

<details>
<summary><strong>Curation scope and review protocol</strong></summary>

The workbook audit covers **5,645 question–setting records**, **628 selections with SQL text different from the workbook official SQL**, and **131 custom selections**. Text differences are not semantic-error counts; corresponding tasks recur across benchmark variants and dialects.

Model-assisted assessment hides SQL sources and PROVE traces. Human reviewers make the final decisions and may consult both. Gold and offline review records are unavailable to the online repair process. Official and TS-SQL gold provide supplementary comparisons.

[Coverage and examples](docs/chery-sql-overview.md)

</details>

<details>
<summary><strong>See how a gold annotation changes a repair's score</strong></summary>

<p align="center"><a href="assets/readme/gold-noise.png"><img src="assets/readme/gold-noise.png" alt="Paper Fig. 4: text and numeric horsepower comparisons yield different results, changing how the same repair is scored." width="620"></a></p>

</details>

<a id="results"></a>
## Results

### Same candidates, four repair methods

**Repair should add value after a strong SQL generator.** We compare four methods on identical candidate queries, using Qwen3.8 27B in non-thinking mode and shared per-question call limits. PROVE achieves the highest Chery-SQL EX in both comparisons.

<p align="center"><a href="assets/readme/spider-comparison.png"><img src="assets/readme/spider-comparison.png" alt="Table II visualized: Spider dev Chery-SQL execution accuracy for the initial DAIL-SQL candidate and four repair methods." width="100%"></a></p>
<p align="center"><a href="assets/readme/bird-comparison.png"><img src="assets/readme/bird-comparison.png" alt="Table II visualized: BIRD SQLite Chery-SQL execution accuracy for the initial DeepEye-SQL candidate and four repair methods." width="100%"></a></p>

A net gain can hide regressions. PROVE makes **95 correct repairs / 29 regressions** on Spider and **49 / 8** on BIRD SQLite; both outcomes matter when assessing a repair system.

<details>
<summary><strong>Comparison setup</strong></summary>

Candidates come from DAIL-SQL (GPT-4) for Spider dev and our DeepEye-SQL reproduction (Qwen3.8 27B) for BIRD SQLite. MapleDoctor, PV-SQL, and Self-Refine are fixed-candidate, budgeted adaptations, not reproductions of their published scores. [Adaptation details](topline/README.md)

</details>

### A 27B repair model and published references

**With PROVE, a 27B repair model reaches the EX range of the listed published systems.** The following comparison uses BIRD's official gold, alongside the controlled repair comparisons above.

<p align="center"><a href="assets/readme/bird-published-reference.png"><img src="assets/readme/bird-published-reference.png" alt="Table II supplementary official-gold BIRD results: DeepEye-SQL plus PROVE reaches 61.40 percent; the highest listed published fixed-prompt reference is 61.00 percent." width="100%"></a></p>

Published references use different generation models, prompts, and resources. This comparison provides context; it does not establish a matched-resource ranking.

<details>
<summary><strong>Full scores and gold versions</strong></summary>

**Spider dev EX (%)**

| Method | Chery-SQL | Official | TS-SQL |
| --- | ---: | ---: | ---: |
| DAIL-SQL | 81.91 | 83.08 | 80.66 |
| MapleDoctor | 85.88 | **84.24** | 84.62 |
| PV-SQL | 82.01 | 83.46 | 80.85 |
| Self-Refine | 86.46 | 84.04 | 85.20 |
| PROVE | **88.30** | 82.21 | **86.85** |

**BIRD Mini-Dev SQLite EX (%)**

| Method | Chery-SQL | Official |
| --- | ---: | ---: |
| DeepEye-SQL | 53.60 | 53.20 |
| MapleDoctor | 52.60 | 52.20 |
| PV-SQL | 48.00 | 47.60 |
| Self-Refine | 53.40 | 53.00 |
| PROVE | **61.80** | **61.40** |

**Published fixed-prompt references, BIRD official EX (%)**

| Model | Official |
| --- | ---: |
| DeepSeek-V4.1-Flash | 61.00 |
| Claude Haiku 5.5 | 59.60 |
| GPT-6 Luna | 54.00 |
| GLM-5.3 | 51.40 |

MapleDoctor ranks first on Spider under official gold. Chery-SQL and TS-SQL change the ranking.

</details>

### Generalization

**Repair gains depend on the model and workload.** The 27B model improves EX in all eight settings. Smaller models improve the Spider family but reduce EX on all three BIRD dialects, so model choice depends on the workload.

<p align="center"><a href="assets/readme/generalization.png"><img src="assets/readme/generalization.png" alt="Paper Fig. 5: Chery-SQL EX across five Spider settings and three BIRD dialects for Qwen3.5 9B, Qwen3 14B, and Qwen3.8 27B repair models." width="100%"></a></p>

The models differ in both version and size. [Explore generalization experiments](experiments/generalization/README.md) · [Full-resolution figure](assets/readme/generalization.pdf)

### Evidence and requirements

**Evidence matters beyond the initial execution result.** Disabling model-requested probes lowers EX on both benchmarks. Task Grounding has a larger net effect on BIRD, where questions often combine conditions and calculation definitions.

**Chery-SQL EX · mean ± sample SD over three 27B evaluations**

| Variant | Spider dev | BIRD SQLite |
| --- | ---: | ---: |
| Full PROVE | 88.20 ± 0.17 | 62.07 ± 0.64 |
| w/o Task Grounding | 87.98 ± 0.11 | 59.33 ± 0.50 |
| w/o Verifiable Evidence | 85.56 ± 0.15 | 55.53 ± 0.12 |

[Explore the ablations](experiments/ablation/README.md)

### Investigation under a shared budget

**More calls do not consistently produce better SQL.** Evidence collection and review share a finite budget; increasing one limit can change how the rest of the repair process uses it.

<p align="center"><a href="assets/readme/budget-analysis.png"><img src="assets/readme/budget-analysis.png" alt="Paper Fig. 6: EX under proposal-attempt, LLM-call and database-call limits; dotted lines indicate initial candidate accuracy." width="100%"></a></p>

These full-benchmark sweeps describe observed accuracy–resource trade-offs rather than an optimal setting. [Budget settings and figure](assets/readme/budget-analysis.pdf)

<details>
<summary><strong>Explore the interaction between probes and call budgets</strong></summary>

<p align="center"><a href="assets/readme/budget-interactions.png"><img src="assets/readme/budget-interactions.png" alt="Paper Fig. 7: EX and mean database calls under combinations of model-call, probe and database-call limits." width="100%"></a></p>

Each configuration is evaluated once on the full benchmarks. Probe limits apply to both diagnosis and review.

</details>

### Offline SalesFlow cases

**Business definitions can be violated even when the query returns a plausible number.** Two offline SalesFlow cases examine missed exclusions and the wrong counting unit. [Explore the public constructed examples](experiments/case_studies/README.md)

<a id="quickstart"></a>
## Quickstart

Run the offline example with **Python 3.11+** from the repository root. Installation creates a local environment and downloads dependencies; the demo itself makes no model requests.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
prove demo --output outputs/demo
```

Success: `status: verified`, with `John 0` and `Brittany 0`. Constructed responses demonstrate the controller; they are not live model outputs. [Full quickstart](docs/quickstart.md) · [Recorded qid 885](trajectories/spider_885/)

<a id="experiments"></a>
## Reproduce the experiments

Prepare the [benchmark databases](data/README.md) and model endpoint, then inspect an experiment plan. Live execution sends benchmark context to the configured endpoint and may incur costs. Without `--resume`, an existing result cell and its trajectories can be replaced; use a fresh `--date` to retain them.

```bash
# Inspect five questions, then execute repair and scoring.
python experiments/comparison/pipeline_spider_dev.py --limit 5
python experiments/comparison/pipeline_spider_dev.py --limit 5 --execute
```

| Explore | What to inspect | Guide |
| --- | --- | --- |
| Repair comparisons | Methods on the same candidates | [Comparison](experiments/comparison/README.md) |
| Datasets, languages, dialects, models | Where repair helps | [Generalization](experiments/generalization/README.md) |
| Task Grounding and verifiable evidence | Component contributions | [Ablation](experiments/ablation/README.md) |
| Resource use and budget sensitivity | Accuracy and investigation cost | [Efficiency](experiments/efficiency/README.md) |
| Repair behavior and errors | Evidence, decisions, and regressions | [Trajectories](trajectories/README.md) · [Cases](experiments/case_studies/README.md) |

<details>
<summary><strong>Experiment coverage</strong></summary>

The current budget and interaction entry points use frozen 60+60-question exploratory matrices and different gold defaults; they do not reproduce the full-benchmark Chery-SQL figures above. Ablation/resource estimates require three matched runs. [Protocol and coverage](docs/paper-alignment.md)

</details>

<details>
<summary><strong>Repository map</strong></summary>

```text
PROVE/
├── src/prove/       Repair loop, database access, and evaluation
├── experiments/     Comparison, generalization, ablation, efficiency, cases
├── evaluation/      Candidate SQL and separate gold SQL
├── data/            Benchmark preparation and download instructions
├── trajectories/    Recorded repair and curation-reference traces
├── configs/         Repair settings and endpoint templates
├── topline/         Fixed-candidate baseline adaptations
└── tests/           Offline checks and database integration tests
```

[Method and modules](docs/method.md) · [Verification](docs/verification.md)

</details>

## Citation

```bibtex
@unpublished{xu2026prove,
  title={PROVE: Progressive Repair of Text-to-SQL with On-Demand, Verifiable Evidence},
  author={Weifeng Xu and Shiqi Fan and Hai Liu and Hanling Yi and Changwang Zhang and Chuang Dai},
  year={2026},
  note={Manuscript}
}
```

[CITATION.cff](CITATION.cff)

## License and materials

The current [LICENSE](LICENSE) is an internal-review notice. Third-party source and data retain their own terms; see [third-party notices](THIRD_PARTY_NOTICES.md). Databases, private connections, model caches, and business snapshots are not bundled.
