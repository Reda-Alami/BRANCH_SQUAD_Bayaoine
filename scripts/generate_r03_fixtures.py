import json
from pathlib import Path

from src.graph.graph_builder import (
    load_damage_classes,
    validate_evidence_store,
    prepare_damage_nodes,
)


OUTPUT_DIR = Path("data/generated/r03-fixtures")

CLASSES = load_damage_classes()

CLASS_IDS = {
    label: class_id
    for class_id, label in CLASSES.items()
}


def create_form_evidence(damage_type, exhaustive):
    """Create a synthetic damage declaration."""

    return {
        "evidence_id": "ev-form-declared-damage",
        "source_type": "form",
        "source_ref": "mock://claim-form/declared-damage",
        "claim": f"Declared damage: {damage_type}",
        "confidence": 1.0,
        "attributes": {
            "declared_damage_types": [damage_type],
            "declaration_exhaustive": exhaustive,
            "is_synthetic": True,
            "is_mock": True
        }
    }


def create_image_evidence(damage_type, confidence):
    """Create a simulated YOLO detection."""

    class_id = CLASS_IDS[damage_type]

    return {
        "evidence_id": f"ev-image-damage-{class_id:03d}",
        "source_type": "image",
        "source_ref": f"mock://vehicle-image/{class_id}",
        "claim": f"Simulated detection of {damage_type}",
        "confidence": confidence,
        "attributes": {
            "class_id": class_id,
            "damage_type": damage_type,
            "bounding_box": [80, 40, 160, 160],
            "mask_area_ratio": 0.04,
            "vehicle_part": None,
            "model_version": "mock-only",
            "same_vehicle_confirmed": True,
            "same_incident_confirmed": True,
            "comparison_scope_confirmed": True,
            "image_coverage_adequate": True,
            "is_mock": True
        }
    }


def create_store(claim_id, evidences):
    """Create a schema-compatible EvidenceStore."""

    return {
        "claim_id": claim_id,
        "domain": "auto",
        "evidences": evidences,
        "fraud": {
            "score": 0.0,
            "signals": []
        },
        "consistency": {
            "status": "ambiguous",
            "issues": [
                "Synthetic R03 test fixture",
                "Fraud assessment pending"
            ]
        }
    }


def main():

    fixtures = [

        create_store("CLM-R03-001", [
            create_form_evidence("dent", True),
            create_image_evidence("dent", 0.95)
        ]),

        create_store("CLM-R03-002", [
            create_form_evidence("dent", True),
            create_image_evidence("broken_glass", 0.95)
        ]),

        create_store("CLM-R03-003", [
            create_image_evidence("dent", 0.95)
        ]),

        create_store("CLM-R03-004", [
            create_form_evidence("dent", True),
            create_image_evidence("broken_glass", 0.40)
        ]),

        create_store("CLM-R03-005", [
            create_form_evidence("dent", True)
        ]),

        create_store("CLM-R03-006", [
            create_form_evidence("dent", False),
            create_image_evidence("broken_glass", 0.95)
        ])
    ]

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for store in fixtures:

        validate_evidence_store(store)

        damages = prepare_damage_nodes(store)

        path = OUTPUT_DIR / f"{store['claim_id']}.json"

        path.write_text(
            json.dumps(store, indent=4),
            encoding="utf-8"
        )

        print(
            f"{store['claim_id']} | "
            f"Evidences: {len(store['evidences'])} | "
            f"Damages: {len(damages)} | "
            f"VALIDATED"
        )

    print("-" * 60)
    print(f"Generated fixtures: {len(fixtures)}")
    print("R03 fixture generation: PASSED")


if __name__ == "__main__":
    main()