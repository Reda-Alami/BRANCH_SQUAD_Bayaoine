from pathlib import Path

from src.graph.neo4j_client import Neo4jClient
from src.fraud.models import FraudAssessment


PROJECT_ROOT = Path(__file__).resolve().parents[2]

EXPLANATION_QUERY_PATH = (
    PROJECT_ROOT
    / "src"
    / "graph"
    / "explanation_paths.cypher"
)


# Explicit allowlist of exportable graph properties.
ALLOWED_PROPERTIES = {
    "Claim": {
        "claim_id",
        "domain",
        "estimated_amount_eur",
        "is_synthetic"
    },
    "Evidence": {
        "claim_id",
        "evidence_id",
        "source_type",
        "source_ref",
        "confidence"
    },
    "Incident": {
        "claim_id",
        "incident_id",
        "date",
        "type"
    },
    "Document": {
        "claim_id",
        "document_id",
        "document_type",
        "source_path",
        "file_hash",
        "is_mock",
        "is_synthetic"
    },
    "RepairEstimate": {
        "claim_id",
        "estimate_id",
        "date",
        "amount_eur"
    },
    "Damage": {
        "claim_id",
        "damage_id",
        "class_id",
        "damage_type",
        "bounding_box",
        "mask_area_ratio",
        "is_mock"
    }
}


PATH_SCHEMAS = {
    "evidence": (
        ["Claim", "Evidence"],
        ["SUPPORTED_BY"]
    ),
    "incident": (
        ["Claim", "Evidence", "Incident"],
        ["SUPPORTED_BY", "DESCRIBES"]
    ),
    "document": (
        ["Claim", "Evidence", "Document"],
        ["SUPPORTED_BY", "SOURCE"]
    ),
    "repair_estimate": (
        ["Claim", "Evidence", "Document", "RepairEstimate"],
        ["SUPPORTED_BY", "SOURCE", "CONTAINS"]
    ),
    "damage": (
        ["Claim", "Evidence", "Damage"],
        ["SUPPORTED_BY", "DETECTS"]
    )
}


REQUIRED_PATH_TYPES = {
    "R01": {
        "evidence",
        "incident",
        "document",
        "repair_estimate"
    },
    "R02": {
        "evidence",
        "document",
        "repair_estimate"
    },
    "R03": {
        "evidence",
        "damage"
    },
    "R04": {
        "evidence",
        "document"
    }
}


def json_safe(value):
    """Convert graph values into JSON-compatible values."""

    if value is None or isinstance(
        value, (str, int, float, bool)
    ):
        return value

    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]

    if isinstance(value, dict):
        return {
            key: json_safe(item)
            for key, item in value.items()
        }

    if hasattr(value, "iso_format"):
        return value.iso_format()

    if hasattr(value, "isoformat"):
        return value.isoformat()

    raise TypeError(
        f"Unsupported graph value: {type(value).__name__}"
    )


def sanitize_path(
    row: dict,
    claim_id: str,
    evidence_ids: list[str]
) -> dict:
    """Validate and sanitize a graph explanation path."""

    path_type = row["path_type"]

    if path_type not in PATH_SCHEMAS:
        raise ValueError("Unsupported explanation path")

    if row["evidence_id"] not in evidence_ids:
        raise ValueError("Unexpected evidence reference")

    expected_labels, expected_relationships = (
        PATH_SCHEMAS[path_type]
    )

    nodes = row["nodes"]
    relationships = row["relationships"]

    if len(nodes) != len(expected_labels):
        raise ValueError("Invalid path length")

    if relationships != expected_relationships:
        raise ValueError("Invalid path relationships")

    sanitized_nodes = []

    for node, expected_label in zip(
        nodes, expected_labels
    ):

        if expected_label not in node["labels"]:
            raise ValueError("Unexpected node label")

        properties = node["properties"]

        if properties.get("claim_id") != claim_id:
            raise ValueError("Cross-claim graph path")

        allowed = ALLOWED_PROPERTIES[expected_label]

        sanitized_properties = {
            key: json_safe(value)
            for key, value in properties.items()
            if key in allowed
        }

        sanitized_nodes.append({
            "label": expected_label,
            "properties": sanitized_properties
        })

    if (
        sanitized_nodes[1]["properties"].get("evidence_id")
        != row["evidence_id"]
    ):
        raise ValueError("Evidence identity mismatch")

    readable_path = expected_labels[0]

    for relationship, label in zip(
        relationships,
        expected_labels[1:]
    ):
        readable_path += (
            f" -[{relationship}]-> {label}"
        )

    return {
        "claim_id": claim_id,
        "evidence_id": row["evidence_id"],
        "path_type": path_type,
        "nodes": sanitized_nodes,
        "relationships": relationships,
        "readable_path": readable_path,
        "verified": True
    }


def retrieve_explanation_paths(
    client: Neo4jClient,
    claim_id: str,
    evidence_ids: list[str]
) -> list[dict]:
    """Retrieve verified paths from Neo4j."""

    if not evidence_ids:
        return []

    query = EXPLANATION_QUERY_PATH.read_text(
        encoding="utf-8"
    )

    rows = client.query(
        query,
        {
            "claim_id": claim_id,
            "evidence_ids": evidence_ids
        }
    )

    paths = [
        sanitize_path(row, claim_id, evidence_ids)
        for row in rows
    ]

    found_evidence = {
        path["evidence_id"]
        for path in paths
    }

    if found_evidence != set(evidence_ids):
        raise ValueError(
            "Incomplete graph explanation coverage"
        )

    return paths


def attach_explanations(
    client: Neo4jClient,
    assessment: FraudAssessment
) -> FraudAssessment:
    """Attach verified graph paths to triggered rules."""

    enriched = assessment.model_copy(deep=True)

    for rule in enriched.rule_results:

        rule.graph_paths = []

        if rule.status != "triggered":
            continue

        paths = retrieve_explanation_paths(
            client,
            enriched.claim_id,
            rule.evidence_ids
        )

        found_types = {
            path["path_type"]
            for path in paths
        }

        required_types = REQUIRED_PATH_TYPES[
            rule.rule_id
        ]

        if not required_types.issubset(found_types):
            raise ValueError(
                f"Incomplete explanation for {rule.rule_id}"
            )

        rule.graph_paths = paths

    return FraudAssessment.model_validate(
        enriched.model_dump()
    )