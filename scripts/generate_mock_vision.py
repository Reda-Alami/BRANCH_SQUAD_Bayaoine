import json
from pathlib import Path

from src.graph.graph_builder import (
    load_damage_classes,
    validate_evidence_store,
    prepare_damage_nodes
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "generated"
    / "mock-vision"
    / "CLM-MOCK-001.json"
)


def generate_mock_evidence() -> dict:
    """Generate simulated detections for all shared YOLO classes."""

    classes = load_damage_classes()
    evidences = []

    for class_id, damage_type in sorted(classes.items()):

        evidence = {
            "evidence_id": f"ev-image-damage-{class_id:03d}",
            "source_type": "image",
            "source_ref": f"mock://vehicle-image/detection-{class_id}",
            "claim": f"Simulated detection of {damage_type}",
            "confidence": round(0.95 - class_id * 0.03, 2),
            "attributes": {
                "class_id": class_id,
                "damage_type": damage_type,
                "bounding_box": [
                    20 + class_id * 30,
                    40,
                    100 + class_id * 30,
                    160
                ],
                "mask_area_ratio": round(
                    0.02 + class_id * 0.01, 2
                ),
                "vehicle_part": None,
                "model_version": "mock-only",
                "is_mock": True
            }
        }

        evidences.append(evidence)

    return {
        "claim_id": "CLM-MOCK-001",
        "domain": "auto",
        "evidences": evidences,
        "fraud": {
            "score": 0.0,
            "signals": []
        },
        "consistency": {
            "status": "ambiguous",
            "issues": [
                "Simulated vision evidence",
                "Fraud assessment pending"
            ]
        }
    }


def main():
    """Generate and validate the mock Vision EvidenceStore."""

    evidence_store = generate_mock_evidence()

    validate_evidence_store(evidence_store)

    damages = prepare_damage_nodes(evidence_store)

    assert len(damages) == 7

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT_PATH.write_text(
        json.dumps(evidence_store, indent=4),
        encoding="utf-8"
    )

    print("Claim ID:", evidence_store["claim_id"])
    print("EvidenceStore validation: PASSED")
    print("Simulated detections:", len(damages))
    print("-" * 50)

    for evidence in evidence_store["evidences"]:

        attributes = evidence["attributes"]

        print(
            f"Class {attributes['class_id']} | "
            f"{attributes['damage_type']} | "
            f"Confidence: {evidence['confidence']:.2f} | "
            f"Mask ratio: {attributes['mask_area_ratio']:.2f}"
        )

    print("-" * 50)
    print("Mock vision generation: SUCCESS")
    print("Output:", OUTPUT_PATH)


if __name__ == "__main__":
    main()