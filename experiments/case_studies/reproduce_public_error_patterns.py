"""Check constructed error patterns on public databases. This does not measure production repair quality.

Run from the repository root; see --help for required inputs. Execution may query local databases. Model runs require a configured endpoint and may incur costs; recorded replay does not contact a model.

Examples (replace placeholder paths and dates):
    .venv/bin/python experiments/case_studies/reproduce_public_error_patterns.py --output /path/to/new-public-patterns.json
"""

from pathlib import Path
import datetime
import hashlib
import json
import sqlite3
import argparse


ROOT = Path(__file__).resolve().parents[2]

CASES = [
    {
        "id": "SF-PUBLIC-01",
        "source_dataset": "BIRD Mini-Dev SQLite",
        "database": "student_club",
        "dataset_dir": "bird-sqlite",
        "salesflow_source": "SalesFlow 2.1.3 reviewed calculation-error workbook, row 10 / case 9",
        "error_pattern": "Missing status filter",
        "question": "How many events have status Open?",
        "reference_sql": "SELECT COUNT(*) FROM event WHERE status = 'Open'",
        "erroneous_sql": "SELECT COUNT(*) FROM event",
        "probe_sql": "SELECT status, COUNT(*) FROM event GROUP BY status ORDER BY status",
        "control_question": "How many events are recorded in total?",
        "control_sql": "SELECT COUNT(*) FROM event",
        "expected_reference": [[13]],
        "expected_erroneous": [[42]],
    },
    {
        "id": "SF-PUBLIC-02",
        "source_dataset": "Spider",
        "database": "museum_visit",
        "dataset_dir": "spider",
        "salesflow_source": "SalesFlow 2.1.3 reviewed calculation-error workbook, row 49 / case 48",
        "error_pattern": "Record count replaced by distinct entity count",
        "question": "How many visit records are there, counting every record even when a visitor appears more than once?",
        "reference_sql": "SELECT COUNT(*) FROM visit",
        "erroneous_sql": "SELECT COUNT(DISTINCT visitor_ID) FROM visit",
        "probe_sql": "SELECT COUNT(*) AS record_count, COUNT(DISTINCT visitor_ID) AS visitor_count FROM visit",
        "control_question": "How many distinct visitors appear in the visit records?",
        "control_sql": "SELECT COUNT(DISTINCT visitor_ID) FROM visit",
        "expected_reference": [[6]],
        "expected_erroneous": [[3]],
    },
]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error("Choose a new output file")
    results = []
    for case in CASES:
        path = ROOT / "data" / case["dataset_dir"] / "database" / case["database"] / (case["database"] + ".sqlite")
        manifest = json.loads((ROOT / "data" / "manifests" / (case["dataset_dir"] + ".json")).read_text())
        expected_hash = manifest["databases"][case["database"]]["sha256"]
        initial_hash = sha256(path)
        assert initial_hash == expected_hash, "Database differs from the pinned snapshot"
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as conn:
            conn.execute("PRAGMA query_only=ON")
            run = lambda sql: [list(row) for row in conn.execute(sql).fetchall()]
            reference, erroneous = run(case["reference_sql"]), run(case["erroneous_sql"])
            probe, control = run(case["probe_sql"]), run(case["control_sql"])
        assert reference == case["expected_reference"]
        assert erroneous == case["expected_erroneous"]
        assert reference != erroneous
        assert control == erroneous, "The same SQL answers the explicitly different control question"
        assert sha256(path) == initial_hash, "Public data must remain unchanged"
        results.append({**case, "database_path_relative_to_PROVE": str(path.relative_to(ROOT)),
                        "database_sha256": initial_hash, "reference_result": reference,
                        "erroneous_result": erroneous, "probe_result": probe,
                        "control_result": control, "both_queries_executable": True,
                        "database_unchanged": True})
    output = {"run_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "sqlite_version": sqlite3.sqlite_version,
              "script_sha256": sha256(Path(__file__)),
              "purpose": "Controlled SQL-error reproduction on public data; not repair-method efficacy or SalesFlow production replay",
              "new_model_calls": 0, "synthetic_database_rows": 0, "results": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"verified_cases": len(results), "model_calls": 0,
                      "database_rows_modified": 0, "output": str(args.output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
