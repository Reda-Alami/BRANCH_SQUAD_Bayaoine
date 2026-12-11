"""Review reference annotations before system evaluation."""

import json
import hashlib

from pathlib import Path
from collections import Counter
from copy import deepcopy

ROOT = Path(__file__).resolve().parents[2]

SOURCE = ROOT / "evaluation/ground_truth/expected.json"

OUTPUT = ROOT / "evaluation/ground_truth/expected_reviewed.json"


def main():

    original = json.loads(
        SOURCE.read_text(encoding="utf-8")
    )

    assert original["annotation_status"] == "pending_review"
    assert len(original["claims"]) == 60

    if OUTPUT.exists():
        raise FileExistsError(
            "Reviewed annotations already exist."
        )

    reviewed = deepcopy(original)

    for target in reviewed["claims"]:

        group = target["group"]

        rules = target["expected_rule_statuses"]

        if group == "G02":

            target["expected_coverage_decision"] = (
                "not_covered"
            )

            target["expected_route"] = "automatic"

            target["routing_assumption"] = (
                "Complete and consistent evidence for "
                "an explicitly excluded mechanical failure."
            )

            target["required_citations"] = ["C-02"]

        elif group in {
            "G04", "G05", "G06B", "G06C"
        }:

            target["expected_coverage_decision"] = (
                "undetermined"
            )

            target["expected_route"] = "fraud_review"

            target["required_citations"] = [
                "C-01", "C-04"
            ]

        else:

            target["expected_coverage_decision"] = (
                "undetermined"
            )

            target["expected_route"] = "human_review"

            target["required_citations"] = [
                "C-01", "C-03"
            ]

        if group == "G06C":

            target["expected_fraud_risk"] = "high"

        elif "triggered" in rules.values():

            target["expected_fraud_risk"] = "elevated"

        elif "unknown" in rules.values():

            target["expected_fraud_risk"] = "unknown"

        else:

            target["expected_fraud_risk"] = "low"

        target["expected_approved_payment_eur"] = None

        target["evaluation_mode"] = "synthetic_raw"

    reviewed["annotation_status"] = (
        "reviewed_pending_team_approval"
    )

    reviewed["annotation_version"] = "1.1"

    reviewed["reference_version"] = "884bdcf"

    reviewed["original_annotations_sha256"] = (
        hashlib.sha256(
            SOURCE.read_bytes()
        ).hexdigest()
    )

    reviewed["limitations"] = [
        "Visual contradiction is not assessable "
        "without verified image evidence.",
        "G02 automatic routing assumes consistent "
        "document extraction and audit.",
        "Automatic acceptance is not represented "
        "in the raw dataset.",
        "Synthetic cases do not establish "
        "real-world fraud detection performance."
    ]

    OUTPUT.write_text(
        json.dumps(
            reviewed,
            indent=2,
            ensure_ascii=False
        ) + "\n",
        encoding="utf-8"
    )

    print("=" * 65)
    print("GROUND TRUTH REVIEW")
    print("=" * 65)

    for field in [
        "expected_coverage_decision",
        "expected_route",
        "expected_fraud_risk"
    ]:

        print("\n" + field + ":")

        counts = Counter(
            item[field]
            for item in reviewed["claims"]
        )

        for key, count in sorted(counts.items()):
            print(f"  {key}: {count}")

    print("\nRULE DISTRIBUTION:")

    for rule_id in ["R01", "R02", "R03", "R04"]:

        counts = Counter(
            item["expected_rule_statuses"][rule_id]
            for item in reviewed["claims"]
        )

        print(rule_id, dict(counts))

    print("\nOriginal annotations preserved: YES")
    print("Inference executed: NO")
    print("Neo4j accessed: NO")
    print("Team approval required: YES")

    print("\nGROUND TRUTH REVIEW: COMPLETED")


if __name__ == "__main__":
    main()
