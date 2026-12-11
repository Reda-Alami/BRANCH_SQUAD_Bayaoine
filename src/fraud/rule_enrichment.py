import json

from pathlib import Path

from src.graph.neo4j_client import Neo4jClient


PROJECT_ROOT = Path(__file__).resolve().parents[2]

PROVENANCE_QUERY_PATH = (
    PROJECT_ROOT
    / "src"
    / "graph"
    / "evidence_provenance.cypher"
)


def unique_values(values):
    """Remove duplicate values while preserving order."""

    return list(dict.fromkeys(values))


def mark_unknown(result, reason):
    """Invalidate a rule when its provenance cannot be verified."""

    return {
        "claim_id": result["claim_id"],
        "rule_id": result["rule_id"],
        "rule_name": result.get("rule_name"),
        "status": "unknown",
        "explanation": reason,
        "evidence_ids": [],
        "source_refs": [],
        "document_ids": [],
        "evidence_provenance": [],
        "provenance_verified": False,
        "is_mock": False
    }


def enrich_rule_result(
    client: Neo4jClient,
    claim_id: str,
    raw_result: dict
) -> dict:
    """Enrich a rule result with verified graph provenance."""

    if raw_result.get("claim_id") != claim_id:
        raise ValueError("Cross-claim rule result")

    result = dict(raw_result)

    result["document_ids"] = []
    result["evidence_provenance"] = []
    result["provenance_verified"] = False

    if result.get("status") == "unknown":

        return mark_unknown(
            result,
            result.get("explanation")
            or "Insufficient reliable evidence."
        )

    evidence_ids = unique_values(
        result.get("evidence_ids") or []
    )

    if not evidence_ids:

        return mark_unknown(
            result,
            "No supporting evidence was provided."
        )

    query = PROVENANCE_QUERY_PATH.read_text(
        encoding="utf-8"
    )

    rows = client.query(
        query,
        {
            "claim_id": claim_id,
            "evidence_ids": evidence_ids
        }
    )

    indexed = {
        row["evidence_id"]: row
        for row in rows
    }

    if (
        len(rows) != len(evidence_ids)
        or set(indexed) != set(evidence_ids)
    ):

        return mark_unknown(
            result,
            "Supporting evidence could not be verified."
        )

    document_ids = []
    source_refs = []
    provenance = []

    is_mock = (
        result.get("is_mock") is True
        or result.get("is_synthetic") is True
    )

    for evidence_id in evidence_ids:

        row = indexed[evidence_id]

        if row["claim_id"] != claim_id:
            raise ValueError("Cross-claim evidence detected")

        source_ref = row.get("source_ref")

        if not isinstance(source_ref, str) or not source_ref.strip():

            return mark_unknown(
                result,
                "Evidence source reference is missing."
            )

        try:

            attributes = json.loads(
                row.get("attributes_json") or "{}"
            )

        except (TypeError, ValueError):

            return mark_unknown(
                result,
                "Invalid evidence attributes."
            )

        if not isinstance(attributes, dict):

            return mark_unknown(
                result,
                "Invalid evidence attributes structure."
            )

        evidence_is_mock = (
            attributes.get("is_mock") is True
            or attributes.get("is_synthetic") is True
            or row.get("claim_is_synthetic") is True
            or source_ref.startswith("mock://")
        )

        documents = row.get("documents") or []

        # Document-based evidence must have an
        # unambiguous source document.
        if row["source_type"] == "pdf":

            if len(documents) != 1:

                return mark_unknown(
                    result,
                    "Missing or ambiguous source document."
                )

        verified_documents = []

        for document in documents:

            document_id = document.get("document_id")
            source_path = document.get("source_path")

            if not document_id or not source_path:

                return mark_unknown(
                    result,
                    "Incomplete document provenance."
                )

            if source_ref.split("#", 1)[0] != source_path:

                return mark_unknown(
                    result,
                    "Document source reference mismatch."
                )

            document_is_mock = (
                document.get("is_mock") is True
                or document.get("is_synthetic") is True
            )

            evidence_is_mock = (
                evidence_is_mock or document_is_mock
            )

            document_ids.append(document_id)

            verified_documents.append({
                "document_id": document_id,
                "document_type": document.get(
                    "document_type"
                ),
                "source_path": source_path,
                "file_hash": document.get("file_hash"),
                "is_mock": document_is_mock
            })

        is_mock = is_mock or evidence_is_mock

        source_refs.append(source_ref)

        provenance.append({
            "claim_id": claim_id,
            "evidence_id": evidence_id,
            "source_type": row["source_type"],
            "source_ref": source_ref,
            "confidence": row.get("confidence"),
            "is_mock": evidence_is_mock,
            "documents": verified_documents
        })

    # Replace unverified references with graph-derived values.
    result["evidence_ids"] = evidence_ids
    result["source_refs"] = unique_values(source_refs)
    result["document_ids"] = unique_values(document_ids)

    result["evidence_provenance"] = provenance
    result["provenance_verified"] = True
    result["is_mock"] = is_mock

    return result