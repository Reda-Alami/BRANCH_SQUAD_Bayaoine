"""Compare saved R03 predictions with reference annotations."""

import json
import hashlib

from pathlib import Path

from metrics import (
    rule_metrics,
    latency_metrics
)


ROOT = Path(__file__).resolve().parents[2]

PREDICTIONS = (
    ROOT / "results/evaluation/visual_predictions.json"
)

TRUTH = (
    ROOT / "evaluation/ground_truth/visual_expected.json"
)

MANIFEST = (
    ROOT / "evaluation/datasets/visual/manifest.json"
)

OUTPUT = (
    ROOT / "results/evaluation/visual_metrics.json"
)


def sha256(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def main():

    if OUTPUT.exists():
        raise FileExistsError(
            "Evaluation results already exist."
        )

    raw = json.loads(
        PREDICTIONS.read_text(encoding="utf-8")
    )

    truth = json.loads(
        TRUTH.read_text(encoding="utf-8")
    )

    assert truth["annotation_status"] == "approved"

    assert raw["manifest_sha256"] == sha256(MANIFEST)

    targets = {
        item["claim_id"]: item
        for item in truth["claims"]
    }

    assert len(targets) == 20
    assert len(raw["predictions"]) == 40

    results = {}
    errors = []

    for mode in [True, False]:

        predictions = [
            item
            for item in raw["predictions"]
            if item["allow_mock"] is mode
        ]

        assert len(predictions) == 20

        assert {
            item["claim_id"]
            for item in predictions
        } == set(targets)

        expected = []
        predicted = []
        latencies = []

        field = (
            "expected_status"
            if mode
            else "expected_without_mock_permission"
        )

        for item in predictions:

            target = targets[item["claim_id"]]

            actual = item["status"]
            reference = target[field]

            expected.append(reference)
            predicted.append(actual)
            latencies.append(item["latency_ms"])

            if actual != reference:

                errors.append({
                    "claim_id": item["claim_id"],
                    "scenario": target["scenario"],
                    "allow_mock": mode,
                    "expected": reference,
                    "predicted": actual,
                    "explanation": item[
                        "assessment"
                    ]["explanation"]
                })

        key = (
            "mock_enabled"
            if mode
            else "mock_disabled"
        )

        results[key] = {
            "classification": rule_metrics(
                expected, predicted
            ),
            "latency": latency_metrics(latencies)
        }

    output = {
        "experiment": "controlled_visual_rule",
        "predictions_sha256": sha256(PREDICTIONS),
        "ground_truth_sha256": sha256(TRUTH),
        "results": results,
        "errors": errors
    }

    OUTPUT.write_text(
        json.dumps(output, indent=2) + "\n",
        encoding="utf-8"
    )

    for mode, result in results.items():

        print("\n" + "=" * 65)
        print(mode.upper())
        print("=" * 65)

        classification = result["classification"]

        print(
            "Accuracy:",
            classification["accuracy"]
        )

        print(
            "Macro F1:",
            classification["macro"]["f1"]
        )

        print(
            "Unknown rate:",
            classification["unknown_rate"]
        )

        print(
            "Assessment coverage:",
            classification["assessment_coverage"]
        )

        print("\nContradiction detection:")

        print(json.dumps(
            classification["contradiction_detection"],
            indent=2
        ))

        print("\nConfusion matrix:")

        print(json.dumps(
            classification["confusion_matrix"],
            indent=2
        ))

        print("\nLatency:")

        print(json.dumps(
            result["latency"],
            indent=2
        ))

    print("\nTotal classification errors:", len(errors))
    print("Saved:", OUTPUT)
    print("\nVISUAL EVALUATION: COMPLETED")


if __name__ == "__main__":
    main()
