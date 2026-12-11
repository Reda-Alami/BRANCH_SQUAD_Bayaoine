"""Execute controlled R03 scenarios without ground truth."""

import json
import sys
import time
import hashlib
import subprocess

from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))

from src.fraud.visual_rule import evaluate_visual_rule

from src.fraud.risk_config import (
    VISUAL_CONFIDENCE_THRESHOLD
)

from src.graph.graph_builder import (
    validate_evidence_store,
    prepare_damage_nodes
)


MANIFEST = (
    ROOT / "evaluation/datasets/visual/manifest.json"
)

OUTPUT = (
    ROOT / "results/evaluation/visual_predictions.json"
)


def sha256(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def prepare_graph_data(store):

    declarations = []
    detections = []

    damages = prepare_damage_nodes(store)

    assert len(damages) == 1

    for evidence in store["evidences"]:

        row = {
            "evidence_id": evidence["evidence_id"],
            "source_ref": evidence["source_ref"],
            "confidence": evidence["confidence"],
            "attributes_json": json.dumps(
                evidence["attributes"]
            )
        }

        if evidence["source_type"] == "form":

            declarations.append(row)

        elif evidence["source_type"] == "image":

            attrs = evidence["attributes"]

            row.update({
                "class_id": attrs["class_id"],
                "damage_type": attrs["damage_type"],
                "bounding_box": attrs["bounding_box"],
                "mask_area_ratio": attrs["mask_area_ratio"],
                "is_mock": attrs["is_mock"]
            })

            detections.append(row)

    return {
        "claim_id": store["claim_id"],
        "declarations": declarations,
        "detections": detections
    }


def main():

    if OUTPUT.exists():
        raise FileExistsError(
            "Predictions already exist. "
            "Refusing to overwrite experimental results."
        )

    manifest = json.loads(
        MANIFEST.read_text(encoding="utf-8")
    )

    assert len(manifest["claims"]) == 20

    predictions = []

    print("=" * 65)
    print("VERICLAIM R03 CONTROLLED BENCHMARK")
    print("=" * 65)

    for entry in manifest["claims"]:

        path = (
            ROOT / entry["source_ref"]
        ).resolve()

        assert path.is_relative_to(MANIFEST.parent)
        assert sha256(path) == entry["sha256"]
        assert entry["is_mock"] is True
        assert entry["is_synthetic"] is True

        store = json.loads(
            path.read_text(encoding="utf-8")
        )

        assert store["claim_id"] == entry["claim_id"]

        validate_evidence_store(store)

        graph_data = prepare_graph_data(store)

        for allow_mock in [True, False]:

            start = time.perf_counter_ns()

            assessment = evaluate_visual_rule(
                graph_data=graph_data,
                confidence_threshold=(
                    VISUAL_CONFIDENCE_THRESHOLD
                ),
                allow_mock=allow_mock
            )

            elapsed_ms = (
                time.perf_counter_ns() - start
            ) / 1_000_000

            predictions.append({
                "claim_id": store["claim_id"],
                "allow_mock": allow_mock,
                "status": assessment["status"],
                "latency_ms": elapsed_ms,
                "assessment": assessment
            })

            print(
                f"{store['claim_id']} | "
                f"Mock: {str(allow_mock):<5} | "
                f"{assessment['status']:<15} | "
                f"{elapsed_ms:.4f} ms"
            )

    assert len(predictions) == 40

    output = {
        "experiment": "controlled_visual_rule",
        "git_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            text=True
        ).strip(),
        "manifest_sha256": sha256(MANIFEST),
        "confidence_threshold": (
            VISUAL_CONFIDENCE_THRESHOLD
        ),
        "total_scenarios": 20,
        "total_predictions": 40,
        "ground_truth_accessed": False,
        "neo4j_accessed": False,
        "predictions": predictions
    }

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT.write_text(
        json.dumps(output, indent=2) + "\n",
        encoding="utf-8"
    )

    for mode in [True, False]:

        counts = Counter(
            item["status"]
            for item in predictions
            if item["allow_mock"] is mode
        )

        print(
            f"\nAllow mock = {mode}:",
            dict(counts)
        )

    print("\nTotal predictions:", len(predictions))
    print("Ground truth accessed: NO")
    print("Neo4j accessed: NO")
    print("Saved:", OUTPUT)
    print("\nVISUAL BENCHMARK EXECUTION: COMPLETED")


if __name__ == "__main__":
    main()
