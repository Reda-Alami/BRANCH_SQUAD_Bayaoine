"""Run the complete VeriClaim evaluation on an isolated database."""

import argparse
import hashlib
import json
import subprocess
import sys
import time
import traceback

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))

from seed_evaluation_database import (
    validate_plan,
    load_query
)

from metrics import latency_metrics


MANIFEST = ROOT / "evaluation/datasets/manifest.json"

PLAN = ROOT / "results/evaluation/graph_seed_plan.json"

OUTPUT = ROOT / "results/evaluation/end_to_end"

EXPECTED_DATABASE = "vericlaim-integration"

FREEZE = (
    ROOT / "evaluation/ground_truth/annotation_freeze.json"
)


def require(condition, message):

    if not condition:
        raise RuntimeError(message)


def sha256(path):

    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, payload):

    with path.open("x", encoding="utf-8") as file:

        json.dump(
            payload,
            file,
            indent=2,
            ensure_ascii=False
        )

        file.write("\n")


def verify_database(client, plan):

    info = client.query(
        "CALL db.info() YIELD name RETURN name"
    )

    require(
        len(info) == 1
        and info[0]["name"] == EXPECTED_DATABASE,
        "Unexpected Neo4j database"
    )

    verification = client.query(
        load_query("verify_seed.cypher")
    )

    expected = {
        "claims": 60,
        "incidents": 60,
        "policies": 4,
        "estimate_documents": 53,
        "repair_estimates": 53
    }

    require(
        verification == [expected],
        "Database initialization mismatch"
    )

    rows = client.query("""
        MATCH (c:Claim)
        RETURN c.claim_id AS claim_id,
               c.claim_origin AS origin,
               c.is_synthetic AS synthetic
    """)

    actual_ids = {
        row["claim_id"] for row in rows
    }

    expected_ids = {
        claim["claim_id"] for claim in plan["claims"]
    }

    require(
        len(rows) == 60
        and actual_ids == expected_ids,
        "Unexpected claims in database"
    )

    require(
        all(
            row["origin"] == "evaluation_dataset"
            and row["synthetic"] is True
            for row in rows
        ),
        "Unexpected claim origin"
    )

    violations = client.query(
        load_query("verify_isolation.cypher")
    )

    require(
        not violations,
        "Cross-claim relationships detected"
    )

    existing_evidence = client.query("""
        MATCH (n)
        WHERE n:Evidence
           OR n:Decision
           OR n:FraudSignal
        RETURN count(n) AS total
    """)

    require(
        existing_evidence[0]["total"] == 0,
        "Database contains previous benchmark results"
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--execute",
        action="store_true"
    )

    parser.add_argument(
        "--confirm-isolated-instance",
        action="store_true"
    )

    parser.add_argument(
        "--confirm-approved-annotations",
        action="store_true"
    )

    args = parser.parse_args()

    plan = validate_plan()

    manifest = json.loads(
        MANIFEST.read_text(encoding="utf-8")
    )

    print("=" * 70)
    print("VERICLAIM END-TO-END BENCHMARK")
    print("=" * 70)

    print("Dataset integrity: PASSED")
    print("Claims:", len(manifest["claims"]))
    print("Execution mode: synthetic_demo")

    if not args.execute:

        print("\nDRY RUN: PASSED")
        print("Neo4j accessed: NO")
        print("Ground truth accessed: NO")

        return

    require(
        args.confirm_isolated_instance,
        "Explicit database isolation confirmation required"
    )

    require(
        args.confirm_approved_annotations,
        "Annotation approval confirmation required"
    )

    require(
        not OUTPUT.exists(),
        "Benchmark output already exists"
    )

    require(
        FREEZE.is_file(),
        "Annotation freeze file is missing"
    )

    freeze = json.loads(
        FREEZE.read_text(encoding="utf-8")
    )

    require(
        freeze["annotation_status"] == "approved",
        "Annotations have not been approved"
    )

    require(
        freeze["team_approval_confirmed_by_operator"] is True,
        "Team approval is missing"
    )

    require(
        freeze["manifest_sha256"] == sha256(MANIFEST),
        "Frozen dataset integrity mismatch"
    )

    require(
        freeze["main_annotations"] == 60,
        "Invalid frozen annotation count"
    )

    annotation_freeze_sha256 = sha256(FREEZE)

    from src.graph.neo4j_client import Neo4jClient

    from src.integration.orchestrator import (
        VeriClaimOrchestrator
    )

    client = Neo4jClient()

    require(
        client.database == EXPECTED_DATABASE,
        "Invalid database configuration"
    )

    with client:
        verify_database(client, plan)

    OUTPUT.mkdir(parents=True)

    predictions_dir = OUTPUT / "predictions"

    predictions_dir.mkdir()

    records = []
    failures = []
    latencies = []

    benchmark_start = time.perf_counter()

    orchestrator = VeriClaimOrchestrator(
        demo_mode=True
    )

    for index, entry in enumerate(
        manifest["claims"],
        start=1
    ):

        claim_id = entry["claim_id"]

        try:

            source = ROOT / entry["source_ref"]

            require(
                sha256(source)
                == entry["files"]["claim.json"],
                "Claim source integrity mismatch"
            )

            claim = json.loads(
                source.read_text(encoding="utf-8")
            )

            require(
                claim["claim_id"] == claim_id,
                "Claim identity mismatch"
            )

            start = time.perf_counter_ns()

            result = orchestrator.process(
                claim,
                source_ref=entry["source_ref"]
            )

            latency_ms = (
                time.perf_counter_ns() - start
            ) / 1_000_000

            require(
                result["claim_id"] == claim_id,
                "Prediction identity mismatch"
            )

            prediction_path = (
                predictions_dir / f"{claim_id}.json"
            )

            write_json(
                prediction_path,
                {
                    "claim_id": claim_id,
                    "latency_ms": latency_ms,
                    "result": result
                }
            )

            records.append({
                "claim_id": claim_id,
                "latency_ms": latency_ms,
                "prediction_file": (
                    prediction_path.relative_to(ROOT)
                    .as_posix()
                ),
                "sha256": sha256(prediction_path)
            })

            latencies.append(latency_ms)

            print(
                f"[{index:02d}/60] "
                f"{claim_id} | SUCCESS | "
                f"{latency_ms:.2f} ms"
            )

        except Exception as error:

            failures.append({
                "claim_id": claim_id,
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc()
            })

            print(
                f"[{index:02d}/60] "
                f"{claim_id} | FAILED: {error}"
            )

            # Stop on the first error because graph writes
            # may have partially completed across components.
            break

    elapsed = time.perf_counter() - benchmark_start

    summary = {
        "experiment": "end_to_end_synthetic_benchmark",
        "git_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True
        ).strip(),
        "git_working_tree_clean": not bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"],
                cwd=ROOT,
                text=True
            ).strip()
        ),
        "manifest_sha256": sha256(MANIFEST),
        "graph_seed_plan_sha256": sha256(PLAN),
        "annotation_freeze_sha256": annotation_freeze_sha256,
        "execution_mode": "synthetic_demo",
        "allow_mock": True,
        "ground_truth_accessed": False,
        "neo4j_accessed": True,
        "total_claims": len(manifest["claims"]),
        "successful_claims": len(records),
        "failed_claims": len(failures),
        "unprocessed_claims": (
            len(manifest["claims"])
            - len(records)
            - len(failures)
        ),
        "latency": (
            latency_metrics(latencies)
            if latencies else None
        ),
        "total_runtime_seconds": elapsed,
        "complete": (
            len(records) == 60 and not failures
        )
    }

    require(
        sha256(FREEZE) == annotation_freeze_sha256,
        "Annotation freeze changed during execution"
    )

    write_json(OUTPUT / "summary.json", summary)
    write_json(OUTPUT / "records.json", records)
    write_json(OUTPUT / "failures.json", failures)

    print("\nEND-TO-END BENCHMARK SUMMARY")

    print(json.dumps(summary, indent=2))

    print("\nSaved:", OUTPUT)

    if not summary["complete"]:
        raise SystemExit(1)

    print("\nEND-TO-END BENCHMARK: COMPLETED")


if __name__ == "__main__":
    main()
