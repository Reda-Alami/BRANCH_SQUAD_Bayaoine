"""Generate controlled R03 evaluation scenarios."""

import json
import random
import hashlib
import sys

from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))

from scripts.generate_r03_fixtures import (
    create_form_evidence,
    create_image_evidence,
    create_store
)

from src.graph.graph_builder import (
    validate_evidence_store,
    prepare_damage_nodes
)


OUTPUT = ROOT / "evaluation/datasets/visual"

TRUTH = (
    ROOT / "evaluation/ground_truth/visual_expected.json"
)

SEED = 42


def write_json(path, payload):

    path.write_text(
        json.dumps(
            payload,
            indent=2,
            ensure_ascii=False
        ) + "\n",
        encoding="utf-8"
    )


def create_case(
    scenario,
    declared,
    detected,
    confidence,
    expected,
    exhaustive=True,
    overrides=None
):

    declaration = create_form_evidence(
        declared, exhaustive
    )

    detection = create_image_evidence(
        detected, confidence
    )

    detection["attributes"]["is_synthetic"] = True

    if overrides:

        detection["attributes"].update(overrides)

    return {
        "scenario": scenario,
        "declaration": declaration,
        "detection": detection,
        "expected_status": expected
    }


def main():

    if TRUTH.exists() or OUTPUT.exists():

        raise FileExistsError(
            "Visual benchmark already exists."
        )

    OUTPUT.mkdir(parents=True)

    cases = []

    # Five consistent visual scenarios.

    for damage, confidence in [
        ("dent", 0.75),
        ("paint_scratch", 0.81),
        ("broken_light", 0.90),
        ("puncture", 0.95),
        ("broken_glass", 0.99)
    ]:

        cases.append(create_case(
            "consistent_damage",
            damage,
            damage,
            confidence,
            "not_triggered"
        ))

    # Five contradictory visual scenarios.

    for declared, detected, confidence in [
        ("dent", "broken_glass", 0.75),
        ("paint_scratch", "missing_part", 0.85),
        ("broken_light", "tear", 0.90),
        ("dent", "puncture", 0.95),
        ("broken_glass", "dent", 0.99)
    ]:

        cases.append(create_case(
            "unexpected_damage",
            declared,
            detected,
            confidence,
            "triggered"
        ))

    # Two low-confidence scenarios.

    for confidence in [0.40, 0.749]:

        cases.append(create_case(
            "low_confidence",
            "dent",
            "broken_glass",
            confidence,
            "unknown"
        ))

    # Two cases with unverified vehicle identity.

    for detected in ["broken_glass", "tear"]:

        cases.append(create_case(
            "unconfirmed_vehicle",
            "dent",
            detected,
            0.95,
            "unknown",
            overrides={
                "same_vehicle_confirmed": False
            }
        ))

    # Two cases with unverified incident identity.

    for detected in ["missing_part", "puncture"]:

        cases.append(create_case(
            "unconfirmed_incident",
            "dent",
            detected,
            0.95,
            "unknown",
            overrides={
                "same_incident_confirmed": False
            }
        ))

    # Two incomplete declarations.

    for detected in ["broken_light", "paint_scratch"]:

        cases.append(create_case(
            "non_exhaustive_declaration",
            "dent",
            detected,
            0.95,
            "unknown",
            exhaustive=False
        ))

    # Insufficient coverage.

    cases.append(create_case(
        "insufficient_coverage",
        "dent",
        "broken_glass",
        0.95,
        "unknown",
        overrides={
            "image_coverage_adequate": False
        }
    ))

    # Unconfirmed comparison scope.

    cases.append(create_case(
        "unconfirmed_scope",
        "dent",
        "tear",
        0.95,
        "unknown",
        overrides={
            "comparison_scope_confirmed": False
        }
    ))

    assert len(cases) == 20

    random.Random(SEED).shuffle(cases)

    manifest = []
    ground_truth = []

    for index, case in enumerate(cases, start=1):

        claim_id = f"CLM-EVAL-VIS-{index:04d}"

        store = create_store(
            claim_id,
            [
                case["declaration"],
                case["detection"]
            ]
        )

        validate_evidence_store(store)

        damages = prepare_damage_nodes(store)

        assert len(damages) == 1

        path = OUTPUT / f"{claim_id}.json"

        write_json(path, store)

        manifest.append({
            "claim_id": claim_id,
            "source_ref": path.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(
                path.read_bytes()
            ).hexdigest(),
            "is_mock": True,
            "is_synthetic": True
        })

        ground_truth.append({
            "claim_id": claim_id,
            "scenario": case["scenario"],
            "expected_status": case["expected_status"],
            "expected_without_mock_permission": "unknown"
        })

    write_json(
        OUTPUT / "manifest.json",
        {
            "dataset_version": "1.0",
            "evaluation_mode": "controlled_visual",
            "seed": SEED,
            "claims": manifest
        }
    )

    write_json(
        TRUTH,
        {
            "annotation_status": "pending_team_approval",
            "claims": ground_truth
        }
    )

    print("=" * 65)
    print("CONTROLLED VISUAL BENCHMARK")
    print("=" * 65)

    print("Total scenarios:", len(cases))

    print("\nSCENARIO DISTRIBUTION:")

    for name, count in sorted(
        Counter(
            case["scenario"] for case in cases
        ).items()
    ):

        print(name, count)

    print("\nEXPECTED STATUS DISTRIBUTION:")

    for status, count in sorted(
        Counter(
            case["expected_status"] for case in cases
        ).items()
    ):

        print(status, count)

    print("\nEvidenceStore validation: 20/20")
    print("Graph damage preparation: 20/20")
    print("Mock evidence: explicitly identified")
    print("Ground truth: separated")
    print("R03 inference executed: NO")
    print("Neo4j accessed: NO")

    print("\nVISUAL BENCHMARK GENERATION: PASSED")


if __name__ == "__main__":
    main()
