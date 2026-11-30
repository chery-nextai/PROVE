# Shared experiment implementation

Category pipelines call these modules rather than copying repair or scoring algorithms. The core controller is in `src/prove/`; official evaluation adapters are in `src/prove/evaluation/`.

| Modules | Responsibility |
| --- | --- |
| `output_policy.py` | Locked replacement of selected score/trajectory cells |
| `repair_pipeline.py` | Repair, independent gold scoring, health checks, output identity and resume |
| `generalization_pipeline.py` | Dataset/model selection, profile validation and private environment setup |
| `efficiency_pipeline.py` | Resource and sweep orchestration |
| `sweep.py` | Fixed ordered question/configuration dispatch and checkpoints |
| `sensitivity_runtime.py` | Isolated parameter variants without mutating default modules |
| `sensitivity_parameters.py`, `budget_parameters.py` | Parameter configurations and matrix order |
| `scoring.py`, `score_matrix.py` | Independent scoring of saved predictions |
| `summarize.py`, `repeat_statistics.py` | Run collection and matched-repeat statistics |
| `plot_sweeps.py`, `report_resources.py` | Complete-matrix figures and recorded resource summaries |

Use category pipelines for ordinary experiments. Direct scoring and analysis helpers do not call models. Repeated statistics require matched metric, gold, sample selection, model and settings; automatic checks do not replace reviewing run identities. Multi-configuration sweep records must be split into their cells before ordinary scoring.

Configuration lives in [configs](../../configs/README.md). The frozen matrix identity is [experiment_matrix_identity.json](../../docs/provenance/experiment_matrix_identity.json). Recorded tokens and timings do not constitute a complete HTTP request ledger.
