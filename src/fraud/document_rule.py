import json
import re

from datetime import date
from itertools import combinations


SUPPORTED_FACT_TYPES = {
    "vehicle_reference",
    "incident_date"
}


def normalize_fact(fact_type, value):
    """Normalize comparable document facts."""

    if not isinstance(value, str):
        return None

    value = value.strip()

    if not value:
        return None

    if fact_type == "vehicle_reference":
        return " ".join(value.upper().split())

    if fact_type == "incident_date":

        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return None

        try:
            return date.fromisoformat(value).isoformat()

        except ValueError:
            return None

    return None


def read_attributes(evidence):
    """Safely decode structured evidence attributes."""

    try:

        attributes = json.loads(
            evidence.get("attributes_json") or "{}"
        )

        return attributes if isinstance(attributes, dict) else {}

    except (TypeError, ValueError):
        return {}


def evaluate_document_rule(
    graph_data: dict,
    confidence_threshold: float = 0.75,
    allow_mock: bool = False
) -> dict:
    """Detect contradictions between comparable document facts."""

    if not 0 <= confidence_threshold <= 1:
        raise ValueError("Invalid confidence threshold")

    result = {
        "claim_id": graph_data["claim_id"],
        "rule_id": "R04",
        "rule_name": "Document contradiction",
        "status": "unknown",
        "contradictions": [],
        "comparisons": [],
        "evidence_ids": [],
        "source_refs": [],
        "document_ids": [],
        "confidence_threshold": confidence_threshold,
        "is_mock": False,
        "explanation": ""
    }

    evidences = graph_data.get(
        "document_evidences", []
    )

    reliable_facts = []
    excluded_facts = 0

    # Validate document evidence before comparison.
    for evidence in evidences:

        attributes = read_attributes(evidence)

        fact_type = attributes.get("fact_type")

        if fact_type not in SUPPORTED_FACT_TYPES:
            continue

        is_mock = (
            attributes.get("is_mock") is True
            or evidence.get("document_is_mock") is True
        )

        is_synthetic = (
            attributes.get("is_synthetic") is True
            or evidence.get("document_is_synthetic") is True
        )

        if (is_mock or is_synthetic) and not allow_mock:
            excluded_facts += 1
            continue

        confidence = evidence.get("confidence")

        if (
            type(confidence) not in (int, float)
            or not confidence_threshold <= confidence <= 1
        ):
            excluded_facts += 1
            continue

        if attributes.get(
            "same_claim_context_confirmed"
        ) is not True:
            excluded_facts += 1
            continue

        evidence_id = evidence.get("evidence_id")
        document_id = evidence.get("document_id")
        source_ref = evidence.get("source_ref")
        source_path = evidence.get("source_path")
        file_hash = evidence.get("file_hash")

        if not all(
            isinstance(value, str) and value.strip()
            for value in [
                evidence_id,
                document_id,
                source_ref,
                source_path,
                file_hash
            ]
        ):
            excluded_facts += 1
            continue

        if not re.fullmatch(r"[a-f0-9]{64}", file_hash):
            excluded_facts += 1
            continue

        if (
            "#" not in source_ref
            or source_ref.split("#", 1)[0] != source_path
        ):
            excluded_facts += 1
            continue

        normalized_value = normalize_fact(
            fact_type,
            attributes.get("fact_value")
        )

        if normalized_value is None:
            excluded_facts += 1
            continue

        reliable_facts.append({
            "evidence_id": evidence_id,
            "document_id": document_id,
            "document_type": evidence.get("document_type"),
            "source_ref": source_ref,
            "source_path": source_path,
            "file_hash": file_hash,
            "fact_type": fact_type,
            "fact_value": normalized_value,
            "confidence": confidence,
            "is_mock": is_mock or is_synthetic
        })

    result["is_mock"] = any(
        fact["is_mock"]
        for fact in reliable_facts
    )

    if len(reliable_facts) < 2:

        result["explanation"] = (
            "Insufficient reliable document evidence."
        )

        return result

    # Detect ambiguous extractions from the same document.
    grouped_facts = {}

    for fact in reliable_facts:

        key = (
            fact["document_id"],
            fact["fact_type"]
        )

        grouped_facts.setdefault(key, set()).add(
            fact["fact_value"]
        )

    ambiguous_keys = {
        key
        for key, values in grouped_facts.items()
        if len(values) > 1
    }

    comparisons = []
    contradictions = []
    ambiguous_comparison = False

    # Compare pairs of reliable document facts.
    for first, second in combinations(reliable_facts, 2):

        if first["fact_type"] != second["fact_type"]:
            continue

        if first["document_id"] == second["document_id"]:
            continue

        if first["source_path"] == second["source_path"]:
            continue

        first_key = (
            first["document_id"],
            first["fact_type"]
        )

        second_key = (
            second["document_id"],
            second["fact_type"]
        )

        if (
            first_key in ambiguous_keys
            or second_key in ambiguous_keys
        ):
            ambiguous_comparison = True
            continue

        different_values = (
            first["fact_value"] != second["fact_value"]
        )

        same_content = (
            first["file_hash"] == second["file_hash"]
        )

        # Different extractions from identical content
        # may indicate an extraction error.
        if same_content and different_values:
            ambiguous_comparison = True
            continue

        comparison = {
            "fact_type": first["fact_type"],
            "value_a": first["fact_value"],
            "value_b": second["fact_value"],
            "document_type_a": first["document_type"],
            "document_type_b": second["document_type"],
            "evidence_ids": [
                first["evidence_id"],
                second["evidence_id"]
            ],
            "document_ids": [
                first["document_id"],
                second["document_id"]
            ],
            "source_refs": [
                first["source_ref"],
                second["source_ref"]
            ],
            "same_content": same_content,
            "is_mock": (
                first["is_mock"] or second["is_mock"]
            ),
            "contradiction": different_values
        }

        comparisons.append(comparison)

        if different_values:
            contradictions.append(comparison)

    result["comparisons"] = comparisons
    result["contradictions"] = contradictions

    if not comparisons:

        result["explanation"] = (
            "No comparable facts from distinct, "
            "unambiguous source documents."
        )

        return result

    if contradictions:

        result["status"] = "triggered"

        supporting_comparisons = contradictions

        explanations = []

        for contradiction in contradictions:

            explanations.append(
                f"Conflicting {contradiction['fact_type']}: "
                f"{contradiction['value_a']} versus "
                f"{contradiction['value_b']}."
            )

        result["explanation"] = " ".join(explanations)

    elif (
        excluded_facts
        or ambiguous_keys
        or ambiguous_comparison
    ):

        result["explanation"] = (
            "Some document facts could not be "
            "reliably evaluated."
        )

        return result

    else:

        result["status"] = "not_triggered"

        supporting_comparisons = comparisons

        result["explanation"] = (
            "No contradiction was found among "
            "the comparable document facts."
        )

    # Preserve evidence and document provenance for XAI.
    for key in [
        "evidence_ids",
        "source_refs",
        "document_ids"
    ]:

        result[key] = list(dict.fromkeys(
            value
            for comparison in supporting_comparisons
            for value in comparison[key]
        ))

    result["is_mock"] = any(
        comparison["is_mock"]
        for comparison in supporting_comparisons
    )

    return result