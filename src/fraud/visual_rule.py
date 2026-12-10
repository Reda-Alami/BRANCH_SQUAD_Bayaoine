import json

from src.graph.graph_builder import load_damage_classes


def evaluate_visual_rule(
    graph_data: dict,
    confidence_threshold: float = 0.75,
    allow_mock: bool = False
) -> dict:
    """Evaluate visual inconsistencies using graph evidence."""

    if not 0 <= confidence_threshold <= 1:
        raise ValueError("Invalid confidence threshold")

    classes = load_damage_classes()
    valid_types = set(classes.values())

    result = {
        "claim_id": graph_data["claim_id"],
        "rule_id": "R03",
        "rule_name": "Visual inconsistency",
        "status": "unknown",
        "declared_damage_types": [],
        "detected_damage_types": [],
        "unexpected_damage_types": [],
        "evidence_ids": [],
        "source_refs": [],
        "confidence_threshold": confidence_threshold,
        "is_mock": False,
        "explanation": ""
    }

    def unknown(reason):
        result["explanation"] = reason
        return result

    def read_attributes(evidence):
        try:
            attributes = json.loads(
                evidence.get("attributes_json") or "{}"
            )
            return attributes if isinstance(attributes, dict) else {}
        except (TypeError, ValueError):
            return {}

    declarations = graph_data.get("declarations", [])
    detections = graph_data.get("detections", [])

    # Require one unambiguous declaration
    if len(declarations) != 1:
        return unknown(
            "Missing or ambiguous structured damage declaration."
        )

    declaration = declarations[0]
    attributes = read_attributes(declaration)

    declared_types = attributes.get("declared_damage_types")

    if (
        not isinstance(declared_types, list)
        or not declared_types
        or not all(
            isinstance(item, str) and item in valid_types
            for item in declared_types
        )
    ):
        return unknown("Invalid declared damage categories.")

    result["declared_damage_types"] = sorted(set(declared_types))

    result["is_mock"] = attributes.get("is_mock") is True

    if result["is_mock"] and not allow_mock:
        return unknown("Mock evidence is disabled.")

    if attributes.get("declaration_exhaustive") is not True:
        return unknown("Damage declaration is not exhaustive.")

    if not declaration.get("source_ref"):
        return unknown("Missing declaration source reference.")

    # Require visual evidence
    if not detections:
        return unknown("No visual damage evidence available.")

    required_confirmations = [
        "same_vehicle_confirmed",
        "same_incident_confirmed",
        "comparison_scope_confirmed",
        "image_coverage_adequate"
    ]

    reliable_detections = []

    for detection in detections:

        image_attributes = read_attributes(detection)

        is_mock = (
            detection.get("is_mock") is True
            or image_attributes.get("is_mock") is True
        )

        if is_mock:
            result["is_mock"] = True

        if is_mock and not allow_mock:
            continue

        confidence = detection.get("confidence")

        if (
            type(confidence) not in (int, float)
            or not confidence_threshold <= confidence <= 1
        ):
            continue

        class_id = detection.get("class_id")
        damage_type = detection.get("damage_type")

        if type(class_id) is not int or class_id not in classes:
            continue

        if damage_type != classes[class_id]:
            continue

        if (
            image_attributes.get("class_id") != class_id
            or image_attributes.get("damage_type") != damage_type
        ):
            continue

        if not all(
            image_attributes.get(key) is True
            for key in required_confirmations
        ):
            continue

        if not detection.get("source_ref"):
            continue

        reliable_detections.append(detection)

    if not reliable_detections:
        return unknown(
            "No sufficiently reliable and comparable visual evidence."
        )

    # Compare declared and observed damage categories
    detected_types = {
        detection["damage_type"]
        for detection in reliable_detections
    }

    unexpected_types = detected_types - set(declared_types)

    result["detected_damage_types"] = sorted(detected_types)
    result["unexpected_damage_types"] = sorted(unexpected_types)

    if unexpected_types:

        result["status"] = "triggered"

        supporting_detections = [
            detection
            for detection in reliable_detections
            if detection["damage_type"] in unexpected_types
        ]

        result["explanation"] = (
            "Unexpected damage categories were detected: "
            + ", ".join(sorted(unexpected_types))
            + ". These categories are absent from the "
              "explicitly exhaustive damage declaration."
        )

    elif len(reliable_detections) != len(detections):

        return unknown(
            "Some visual detections could not be reliably evaluated."
        )

    else:

        result["status"] = "not_triggered"

        supporting_detections = reliable_detections

        result["explanation"] = (
            "No unexpected damage category was found "
            "among the comparable visual detections."
        )

    # Preserve evidence traceability
    supporting_evidence = [
        declaration,
        *supporting_detections
    ]

    result["evidence_ids"] = list(dict.fromkeys(
        evidence["evidence_id"]
        for evidence in supporting_evidence
    ))

    result["source_refs"] = list(dict.fromkeys(
        evidence["source_ref"]
        for evidence in supporting_evidence
    ))

    return result