"""Validate evaluation dataset integrity without running agents."""

import json
import hashlib

from pathlib import Path
from collections import Counter
from datetime import date

import fitz


ROOT = Path(__file__).resolve().parents[2]

DATA = ROOT / "data/evaluation"

MANIFEST = ROOT / "evaluation/datasets/manifest.json"

TRUTH = ROOT / "evaluation/ground_truth/expected.json"


def load_json(path):

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def sha256(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def main():

    manifest = load_json(MANIFEST)
    truth = load_json(TRUTH)

    policies = {
        policy["policy_id"]: policy
        for policy in load_json(
            ROOT / "data/synthetic-dataset/policies.json"
        )
    }

    entries = manifest["claims"]
    targets = truth["claims"]

    claim_ids = {
        entry["claim_id"]
        for entry in entries
    }

    target_ids = {
        target["claim_id"]
        for target in targets
    }

    assert len(entries) == 60
    assert len(targets) == 60
    assert len(claim_ids) == 60
    assert claim_ids == target_ids

    assert manifest["seed"] == 42

    assert truth["annotation_status"] == "pending_review"

    checks = Counter()

    registered_files = set()

    forbidden_fields = {
        "expected_route",
        "expected_rule_statuses",
        "expected_triggered_rules",
        "expected_unknown_rules",
        "contractual_target",
        "annotation_rationale",
        "ground_truth",
        "controlled_visual_target",
        "visual_fixture_required",
        "group"
    }

    for entry in entries:

        claim_id = entry["claim_id"]

        source = (
            ROOT / entry["source_ref"]
        ).resolve()

        workspace = (DATA / claim_id).resolve()

        assert source == workspace / "claim.json"

        claim = load_json(source)

        assert claim["claim_id"] == claim_id

        assert claim["policy_id"] in policies

        assert not forbidden_fields.intersection(claim)

        assert claim.get("claim_origin") != "user_created"

        assert entry["is_synthetic"] is True

        incident_date = date.fromisoformat(
            claim["incident"]["date"]
        )

        policy = policies[claim["policy_id"]]

        assert (
            date.fromisoformat(policy["effective_from"])
            <= incident_date
            <= date.fromisoformat(policy["effective_to"])
        )

        checks["valid_policy_references"] += 1

        expected_files = {
            "claim.json",
            *claim["attachments"]
        }

        assert len(claim["attachments"]) == len(
            set(claim["attachments"])
        )

        assert set(entry["files"]) == expected_files

        actual_files = {
            path.name
            for path in workspace.iterdir()
            if path.is_file()
        }

        assert actual_files == expected_files

        for filename, digest in entry["files"].items():

            assert Path(filename).name == filename

            path = workspace / filename

            assert not path.is_symlink()

            assert path.resolve().is_relative_to(
                workspace
            )

            assert path.is_file()

            assert sha256(path) == digest

            registered_files.add(path.resolve())

            checks["valid_file_hashes"] += 1

            if path.suffix.lower() == ".pdf":

                with fitz.open(path) as document:

                    assert len(document) == 1

                    text = document[0].get_text()

                    assert text.strip()

                    assert f"Claim ID: {claim_id}" in text

                    assert (
                        f"Policy ID: {claim['policy_id']}"
                        in text
                    )

                    checks["readable_pdfs"] += 1

                    checks["document_identity_matches"] += 1

        checks["valid_claims"] += 1

    actual_dataset_files = {
        path.resolve()
        for path in DATA.rglob("*")
        if path.is_file()
    }

    assert actual_dataset_files == registered_files

    assert checks["valid_claims"] == 60
    assert checks["valid_file_hashes"] == 233
    assert checks["readable_pdfs"] == 173
    assert checks["document_identity_matches"] == 173

    groups = Counter(
        target["group"] for target in targets
    )

    assert dict(groups) == {
        "G01": 10,
        "G02": 10,
        "G03": 10,
        "G04": 10,
        "G05": 10,
        "G06A": 4,
        "G06B": 4,
        "G06C": 2
    }

    print("=" * 65)
    print("DATASET INTEGRITY AUDIT")
    print("=" * 65)

    for name, count in checks.items():

        print(f"{name}: {count}")

    print("\nSCENARIO DISTRIBUTION:")

    for name, count in sorted(groups.items()):

        print(name, count)

    print("\nGround truth: separated")
    print("Unexpected dataset files: 0")
    print("Duplicate claim identifiers: 0")
    print("Inference executed: NO")
    print("Neo4j accessed: NO")

    print("\nDATASET INTEGRITY AUDIT: PASSED")


if __name__ == "__main__":
    main()
