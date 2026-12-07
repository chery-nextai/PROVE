<p align="center"><img src="assets/readme/prove-nextai-logo.svg" alt="PROVE and CHERY NEXTAI. From evidence to better SQL." width="100%"></p>

<h1 align="center">PROVE</h1>
<p align="center"><strong>Progressive Repair of Text-to-SQL with On-Demand, Verifiable Evidence</strong></p>
<p align="center"><a href="https://github.com/simon-xu-dev">Weifeng Xu</a> · <a href="https://github.com/chery-nextai">Shiqi Fan</a> · <a href="https://github.com/chery-nextai">Hai Liu</a> · <a href="https://github.com/chery-nextai">Hanling Yi</a> · <a href="https://github.com/chery-nextai">Changwang Zhang</a> · <a href="https://github.com/chery-nextai">Chuang Dai</a><br><a href="https://github.com/chery-nextai">NEXTAI Research Institute</a>, <a href="https://www.chery.cn/">Chery Group</a></p>
<p align="center">
  <a href="https://simon-xu-dev.github.io/prove-project/"><img src="https://img.shields.io/badge/Project-Page-086352?style=flat&amp;logo=googlechrome&amp;logoColor=white" alt="Project Page"></a>
  <img src="https://img.shields.io/badge/arXiv-Coming_soon-b31b1b?style=flat&amp;logo=arxiv&amp;logoColor=white" alt="arXiv: Coming soon">
  <a href="https://github.com/chery-nextai/PROVE/stargazers"><img src="https://img.shields.io/github/stars/chery-nextai/PROVE?style=social" alt="GitHub Stars"></a>
  <a href="https://simon-xu-dev.github.io/prove-project/"><img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fcountapi.mileshilliard.com%2Fapi%2Fv1%2Fget%2Fchery_nextai_prove_project_page_views&amp;query=%24.value&amp;label=Project+views&amp;color=086352&amp;logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0xMiA0QzYgNCAyIDkgMSAxMmMxIDMgNSA4IDExIDhzMTAtNSAxMS04Yy0xLTMtNS04LTExLTh6bTAgM2E1IDUgMCAxIDEgMCAxMCA1IDUgMCAwIDEgMC0xMHptMCAyYTMgMyAwIDEgMCAwIDYgMyAzIDAgMCAwIDAtNnoiLz48L3N2Zz4%3D&amp;cacheSeconds=300" alt="Project page views"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#news">News</a> · <a href="#demo">Demo</a> · <a href="#quickstart">Quickstart</a> · <a href="#method">Method</a> · <a href="#chery-sql">Chery-SQL</a> · <a href="#results">Results</a></p>

<a id="overview"></a>
## Overview

LLM-generated SQL can execute successfully yet fail to answer the question correctly, as documented in [SQLens](https://arxiv.org/abs/2506.04494). **PROVE progressively repairs candidate SQL using question requirements and on-demand database evidence, within shared per-question call budgets.**

<p align="center"><a href="assets/readme/prove-concept.png"><img src="assets/readme/prove-concept.png" alt="PROVE uses question requirements and database evidence to progressively repair generated SQL. Chery-SQL combines anonymous model assessment and human review across five Spider-family datasets and three BIRD dialects; gold SQL is used only for evaluation." width="100%"></a></p>

Key contributions:

- **PROVE:** progressive SQL repair guided by question requirements and on-demand evidence, within shared per-question budgets.
- **Chery-SQL:** human-reviewed gold SQL and review records for the Spider family and BIRD Mini-Dev.
- **Benchmark and application evaluation.** We evaluate PROVE across datasets, languages, SQL dialects, and 9B, 14B, and 27B repair models. PROVE also corrected two queries from SalesFlow, a production automotive sales assistant, in offline validation.

<a id="news"></a>
## News

- **[2026.12]** Released the PROVE code and [Chery-SQL](#chery-sql).

<a id="motivation"></a>
<a id="demo"></a>
## Why SQL Repair Matters: PROVE in Action

<p align="center"><a href="assets/readme/demo.mp4"><img src="assets/readme/demo.gif" alt="Spider dev question 885: PROVE investigates two missing students and repairs both the join and the count, restoring all 16 students." width="100%"></a></p>

[Watch the full demo](assets/readme/demo.mp4) · [Try the offline replay](#quickstart)

The benchmark’s gold queries miss the same students. That makes this case a starting point for both [PROVE’s repair method](#method) and [Chery-SQL’s review of benchmark annotations](#chery-sql).

<details>
<summary><strong>Case evidence and paper figure</strong></summary>

[Recorded Spider qid 885](trajectories/spider_885/) · [Paper Figure 1](assets/readme/motivation.png)

The demo computes the join-only result as a counterfactual to show why the two edits must be made together.

</details>

<a id="quickstart"></a>
## Quickstart

Start with the offline demo, then run one Spider dev question through repair and scoring before reproducing a full experiment.

### Prerequisites

- **Offline demo:** Git, Python 3.11+, and pip. No model endpoint or benchmark download is needed.
- **Live experiments:** an OpenAI-compatible chat-completions endpoint and the matching [benchmark databases](data/README.md). MySQL and PostgreSQL also need [read-only database services and drivers](docs/native-databases.md).

### 1. Install and run the offline demo

```bash
git clone https://github.com/chery-nextai/PROVE.git
cd PROVE
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
prove demo --output outputs/demo
```

**Success:** the demo reports `status: verified`, `John 0`, and `Brittany 0`. It uses constructed model responses. To replay the recorded paper case instead, [prepare Spider](#prepare-benchmark-data) and run `python experiments/case_studies/replay_intro.py`. Expect `matched: true` and `network_requests: 0`.

### 2. Configure Environment

For live repair, export the base URL and exact served model name in the same shell. Replace the sample values with your deployment settings. Supply `PROVE_API_KEY` privately if your endpoint requires authentication.

```bash
export PROVE_BASE_URL='http://localhost:8000/v1'
export PROVE_MODEL='your-served-model-name'
# If required, set PROVE_API_KEY in this shell using your secret manager.
```

PROVE reads exported variables; copying [`.env.example`](.env.example) alone does not load them. For the paper’s model scale experiments, configure the [9B, 14B, and 27B endpoint profiles](configs/README.md). Match the model deployment and [repair settings](configs/repair_settings.json) to the experiment.

<a id="prepare-benchmark-data"></a>
### 3. Prepare the benchmark data

Download and extract [Spider](https://drive.google.com/file/d/1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J/view). Replace the path below with the extracted folder. The importer copies verified database files into the repository. Tasks, candidate SQL, and evaluation gold are already included.

```bash
prove prepare-data --dataset spider --from /path/to/extracted-spider
prove check-data --dataset spider --deep
```

**Success:** `ready: true`. For BIRD SQLite and the Spider variants, follow the preparation commands in [Benchmark data](data/README.md). Use the [native database guide](docs/native-databases.md) for MySQL and PostgreSQL.

### 4. Run and check one question

Use a date that you have not used for this dataset, method, and model. The first command prints the plan; only the second sends benchmark questions, schema, and evidence to the endpoint and may incur costs.

```bash
RUN_DATE=$(date +%F)
python experiments/comparison/pipeline_spider_dev.py --limit 1 --date "$RUN_DATE"
python experiments/comparison/pipeline_spider_dev.py --limit 1 --date "$RUN_DATE" --execute
```

**Success:** `pipeline.json` reports `state: completed`, `technical_smoke_pass: true`, and `valid: true`. Follow the printed `report.md` path to compare candidate and repaired SQL scores. The matching trajectories are under `trajectories/spider/prove/<model>/<date>/`.

<a id="experiments"></a>
### 5. Reproduce the experiments

After the one-question run passes, change `--limit 1` to `--full` and pick a fresh `--date`. Check the expected question count in the plan and in the completed report. Use `--resume` only for an interrupted run with the same date, scope, and configuration. An execution without `--resume` can replace the selected result cell and trajectories.

| Experiment | What it compares | Run guide |
| --- | --- | --- |
| Comparison | Repair methods on the same Spider dev and BIRD SQLite candidates | [Comparison](experiments/comparison/README.md) |
| Generalization | Datasets, languages, SQL dialects, and model scales | [Generalization](experiments/generalization/README.md) |
| Ablation | Task Grounding and verifiable evidence | [Ablation](experiments/ablation/README.md) |
| Efficiency | Calls, latency, and accuracy under different budgets | [Efficiency](experiments/efficiency/README.md) |
| Case studies | Evidence, repair decisions, and regressions | [Cases](experiments/case_studies/README.md) · [Trajectories](trajectories/README.md) |

<details>
<summary><strong>Reproduction scope</strong></summary>

The budget and interaction entry points use fixed 60+60-question exploratory matrices and different gold defaults from the full-benchmark Chery-SQL figures. Ablation and resource estimates require three matched runs. [Paper protocol and coverage](docs/paper-alignment.md)

[Full setup guide](docs/quickstart.md) · [Verification](docs/verification.md)

</details>

### Code map

```text
src/prove/
├── cli.py            Commands for repair, demo, and benchmark data
├── pipeline.py       Grounding, proposal loop, and accepted SQL checkpoints
├── prompts.py        Instructions for grounding, proposal, and review
├── stages.py         SQL change analysis and proposal review
├── evidence.py       Turns database probe results into observations
├── database.py       Read-only query execution and call accounting
└── evaluation/       Scores saved predictions against separate gold SQL

experiments/          Paper experiment pipelines
configs/              Repair settings and endpoint profiles
evaluation/           Candidate SQL and gold SQL
trajectories/         Recorded repair evidence and decisions
```

[Trace the repair loop](src/prove/pipeline.py) · [Inspect proposal review](src/prove/stages.py) · [Follow evaluation](src/prove/evaluation/runner.py)

<a id="method"></a>
## Method

**PROVE extracts what the answer must contain, then uses database observations to diagnose and review each repair.** Task Grounding reads the question and allowed context. The repair loop then uses execution feedback and targeted read-only probes to propose a complete query.

<p align="center"><a href="docs/method-explainer.html"><img src="assets/readme/method-explainer-preview.png" alt="The three PROVE stages and their inputs and outputs. Review can request evidence for the same SQL pair, accept a proposal, or keep the current SQL. Further repair shares the question's call budgets." width="100%"></a></p>

Only proposals that pass programmatic checks and semantic review update the current SQL. If further repair is needed and budget permits, PROVE continues from that query with the same requirements and accumulated evidence. When the loop ends, it returns the latest accepted SQL, or the original SQL if no proposal passed.

[Explore the repair loop](docs/method-explainer.html) (download and open in a browser) · [Paper framework figure](assets/readme/framework.png) · [Implementation](docs/method.md) · [Watch the case demo](#demo)

<a id="chery-sql"></a>
## Chery-SQL

**Gold SQL can miss what the question asks for.** Chery-SQL reviews and corrects benchmark gold SQL while preserving the original questions and databases.

<p align="center"><a href="assets/readme/chery-sql-review.png"><img src="assets/readme/chery-sql-review.png" alt="How to build Chery-SQL. Anonymous model review uses read-only execution results. Human reviewers decide whether to keep or correct gold SQL for five Spider datasets and three BIRD Mini-Dev dialects." width="100%"></a></p>

Chery-SQL is the primary gold SQL for evaluating PROVE. We also report scores against official gold SQL and, for the Spider family, TS-SQL-based gold. Scoring compares saved predictions with gold SQL after repair.

[Browse gold SQL](evaluation/gold_sql/chery_sql/README.md) · [PROVE traces for gold SQL review](trajectories/chery_sql/README.md) · [Datasets and examples](docs/chery-sql-overview.md) · [Paper Figure 3](assets/readme/chery-construction.png)

<details>
<summary><strong>See how a gold annotation changes a repair's score</strong></summary>

<p align="center"><a href="assets/readme/gold-noise.png"><img src="assets/readme/gold-noise.png" alt="Paper Fig. 4: text and numeric horsepower comparisons yield different results, changing how the same repair is scored." width="620"></a></p>

</details>

<a id="results"></a>
## Results

How much can PROVE improve SQL from leading open-source Text-to-SQL systems? We start with the same candidate queries for every repair method, then check whether the gains hold across datasets, languages, SQL dialects, and repair models. Ablations and call budgets help explain the gains and their cost. Two offline SalesFlow cases show what this looks like on business queries.

### Performance

We repair SQL from two leading open-source Text-to-SQL frameworks. The DAIL-SQL submission with GPT-4 and self-consistency reached **No. 1 on Spider 1.0 Test** (86.6% EX). DeepEye-SQL with Qwen3.6 27B ranks **No. 11 on the BIRD Test EX leaderboard** (78.42% EX, checked December 7, 2026). These are the generators’ published test results. [Spider leaderboard](https://yale-lily.github.io/spider#leaderboard---execution-with-values) · [BIRD leaderboard](https://bird-bench.github.io/) · [DAIL-SQL code](https://github.com/BeachWang/DAIL-SQL) · [DeepEye-SQL code](https://github.com/HKUSTDial/DeepEye-SQL)

With Qwen3.8 27B as the repair model, PROVE raises execution accuracy (EX) from **81.91% to 88.30%** on Spider dev and from **53.60% to 61.80%** on BIRD Mini-Dev SQLite, using Chery-SQL gold SQL.

<p align="center"><a href="assets/readme/repair-performance.png"><img src="assets/readme/repair-performance.png" alt="Top panels compare four repair methods on identical candidate SQL scored with Chery-SQL. The bottom panel compares DeepEye-SQL with PROVE 27B (61.40% EX) against four published fixed-prompt baselines scored with official gold SQL on BIRD Mini-Dev SQLite." width="100%"></a></p>

**27B repair reaches the range of published BIRD baselines.** DeepEye-SQL with PROVE reaches **61.40%** EX on BIRD Mini-Dev SQLite under official gold SQL, alongside **61.00%** for DeepSeek-V4.1-Flash, the highest of the four fixed-prompt baselines listed in the paper. Those baselines use different generation models, prompts, and resources. [BIRD Mini-Dev results](https://bird-bench.github.io/#bird-mini-dev)

PROVE fixes **95** queries and introduces **29** regressions on Spider dev. On BIRD Mini-Dev SQLite, it fixes **49** and introduces **8** regressions.

<details>
<summary><strong>Full scores, gold SQL versions, and published BIRD baselines</strong></summary>

Spider dev starts from DAIL-SQL outputs (GPT-4). BIRD Mini-Dev SQLite starts from our DeepEye-SQL reproduction (Qwen3.8 27B). Each repair method receives the same candidate SQL and uses the same repair model. [Baseline adaptations](topline/README.md)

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

**Published BIRD fixed-prompt scores with official gold SQL (EX, %)**

| Model | Official |
| --- | ---: |
| DeepSeek-V4.1-Flash | 61.00 |
| Claude Haiku 5.5 | 59.60 |
| GPT-6 Luna | 54.00 |
| GLM-5.3 | 51.40 |

The choice of gold SQL changes the Spider dev ranking. MapleDoctor leads with official gold SQL. PROVE leads with Chery-SQL and TS-SQL-based gold.

</details>

### Generalization

**With Qwen3.8 27B, PROVE improves EX on all five Spider-family datasets and all three BIRD Mini-Dev dialects.** The 9B and 14B models improve EX across the Spider family but reduce it on SQLite, MySQL, and PostgreSQL in BIRD Mini-Dev.

<p align="center"><a href="assets/readme/generalization.png"><img src="assets/readme/generalization.png" alt="Paper Figure 5. Chery-SQL execution accuracy across five Spider-family datasets and three BIRD Mini-Dev SQL dialects for Qwen3.5 9B, Qwen3 14B, and Qwen3.8 27B." width="100%"></a></p>

Each benchmark uses the same candidate SQL for all three repair models. The Qwen versions differ as well as the parameter counts. [Generalization experiments](experiments/generalization/README.md) · [Full-resolution figure](assets/readme/generalization.pdf)

### Evidence and requirements

Removing on-demand database probes lowers EX on both benchmarks. Removing Task Grounding has a larger effect on BIRD Mini-Dev SQLite, where questions often combine filters, grouping, and calculation rules.

**Chery-SQL EX (%) · mean ± sample SD over three runs with Qwen3.8 27B**

| Variant | Spider dev | BIRD Mini-Dev SQLite |
| --- | ---: | ---: |
| Full PROVE | 88.20 ± 0.17 | 62.07 ± 0.64 |
| Without Task Grounding | 87.98 ± 0.11 | 59.33 ± 0.50 |
| Without Verifiable Evidence | 85.56 ± 0.15 | 55.53 ± 0.12 |

[Explore the ablations](experiments/ablation/README.md)

### Resource use and call budgets

PROVE averages **2.69 model calls and 2.20 database calls** per Spider dev question, compared with **3.49 model calls and 4.17 database calls** on BIRD Mini-Dev SQLite. These averages come from three runs with Qwen3.8 27B.

<p align="center"><a href="assets/readme/budget-analysis.png"><img src="assets/readme/budget-analysis.png" alt="Paper Figure 6. Execution accuracy as the limits on proposal attempts, model calls, or database calls vary. Dotted lines show initial candidate accuracy." width="100%"></a></p>

Higher call limits do not consistently improve EX. The paper evaluates each budget configuration on the full Spider dev and BIRD Mini-Dev SQLite benchmarks. [Full-resolution budget figure](assets/readme/budget-analysis.pdf)

<details>
<summary><strong>How probe limits interact with call budgets</strong></summary>

<p align="center"><a href="assets/readme/budget-interactions.png"><img src="assets/readme/budget-interactions.png" alt="Paper Figure 7. Execution accuracy and mean database calls across different limits on model calls, probes, and database calls." width="100%"></a></p>

Probe limits apply to both diagnosis and review.

</details>

### Offline SalesFlow cases

In two offline cases from SalesFlow, a production automotive sales assistant, PROVE fixed errors missed by existing checks. One repair excluded canceled test-drive appointments. The other counted appointments instead of customers. [Case study guide](experiments/case_studies/README.md)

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
