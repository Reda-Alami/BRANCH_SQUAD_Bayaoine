"""Freeze approved evaluation annotations."""

import argparse
import hashlib
import json
import subprocess

from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

TRUTH = (
    ROOT / "evaluation/ground_truth/expected_reviewed.json"
)

VISUAL_TRUTH = (
    ROOT / "evaluation/ground_truth/visual_expected.json"
)

MANIFEST = ROOT / "evaluation/datasets/manifest.json"

VISUAL_MANIFEST = (
    ROOT / "evaluation/datasets/visual/manifest.json"
)

OUTPUT = (
    ROOT / "evaluation/ground_truth/annotation_freeze.json"
)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_ids(truth, manifest, expected_count):

    expected_ids = [
        item["claim_id"]
        for item in manifest["claims"]
    ]

    actual_ids = [
        item["claim_id"]
        for item in truth["claims"]
    ]

    require(
        len(expected_ids) == expected_count
        and len(set(expected_ids)) == expected_count,
        "Invalid manifest identifiers"
    )

    require(
        len(actual_ids) == expected_count
        and len(set(actual_ids)) == expected_count,
        "Invalid annotation identifiers"
    )

    require(
        set(expected_ids) == set(actual_ids),
        "Manifest and annotation identities differ"
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--freeze",
        action="store_true"
    )

    parser.add_argument(
        "--confirm-team-approval",
        action="store_true"
    )

    args = parser.parse_args()

    truth = load_json(TRUTH)
    visual_truth = load_json(VISUAL_TRUTH)

    manifest = load_json(MANIFEST)
    visual_manifest = load_json(VISUAL_MANIFEST)

    validate_ids(truth, manifest, 60)

    validate_ids(
        visual_truth, visual_manifest, 20
    )

    print("=" * 65)
    print("VERICLAIM ANNOTATION FREEZE")
    print("=" * 65)

    print("Main annotation identities: PASSED")
    print("Visual annotation identities: PASSED")

    print(
        "Main annotation status:",
        truth["annotation_status"]
    )

    print(
        "Visual annotation status:",
        visual_truth["annotation_status"]
    )

    if not args.freeze:

        print("\nDRY RUN: PASSED")
        print("Annotations modified: NO")
        print("Annotations frozen: NO")
        print("Neo4j accessed: NO")

        return

    require(
        args.confirm_team_approval,
        "Explicit team approval required"
    )

    require(
        truth["annotation_status"] == "approved",
        "Main annotations are not approved"
    )

    require(
        visual_truth["annotation_status"] == "approved",
        "Visual annotations are not approved"
    )

    require(
        not (
            ROOT / "results/evaluation/end_to_end"
        ).exists(),
        "End-to-end benchmark already exists"
    )

    payload = {
        "freeze_version": "1.0",
        "annotation_status": "approved",
        "frozen_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "reference_git_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True
        ).strip(),
        "ground_truth_sha256": sha256(TRUTH),
        "visual_ground_truth_sha256": sha256(
            VISUAL_TRUTH
        ),
        "manifest_sha256": sha256(MANIFEST),
        "visual_manifest_sha256": sha256(
            VISUAL_MANIFEST
        ),
        "main_annotations": 60,
        "visual_annotations": 20,
        "team_approval_confirmed_by_operator": True
    }

    with OUTPUT.open("x", encoding="utf-8") as file:

        json.dump(payload, file, indent=2)
        file.write("\n")

    print("\nSaved:", OUTPUT)
    print("Freeze SHA-256:", sha256(OUTPUT))
    print("\nANNOTATION FREEZE: COMPLETED")


if __name__ == "__main__":
    main()
