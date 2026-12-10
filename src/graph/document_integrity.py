"""Synchronize hashes of existing repair documents."""

import hashlib
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = (PROJECT_ROOT / "data").resolve()


LEGACY_DOCUMENT_EVIDENCE_IDS = {
    "ev-pdf-estimate-date",
    "ev-pdf-estimate-amount"
}


def prepare_document_hashes(
    evidence_store: dict
) -> list[dict]:
    """Validate document paths and calculate SHA-256."""

    documents = {}

    for evidence in evidence_store["evidences"]:

        evidence_id = evidence["evidence_id"]

        if evidence_id not in LEGACY_DOCUMENT_EVIDENCE_IDS:
            continue

        if evidence["source_type"] != "pdf":
            raise ValueError(
                f"Invalid document source: {evidence_id}"
            )

        source_ref = evidence.get("source_ref")

        if (
            not isinstance(source_ref, str)
            or "#" not in source_ref
        ):
            raise ValueError(
                f"Invalid source reference: {evidence_id}"
            )

        source_path, fragment = source_ref.split("#", 1)

        if not source_path or not fragment:
            raise ValueError(
                "Incomplete document source reference"
            )

        relative_path = Path(source_path)

        if relative_path.is_absolute():
            raise ValueError(
                "Absolute document paths are not allowed"
            )

        file_path = (
            PROJECT_ROOT / relative_path
        ).resolve()

        if not file_path.is_relative_to(DATA_ROOT):
            raise ValueError(
                "Document outside authorized data directory"
            )

        if not file_path.is_file():
            raise FileNotFoundError(
                f"Document not found: {source_path}"
            )

        normalized_path = file_path.relative_to(
            PROJECT_ROOT
        ).as_posix()

        if source_path != normalized_path:
            raise ValueError(
                "Non-canonical document source path"
            )

        if normalized_path not in documents:

            documents[normalized_path] = {
                "source_path": normalized_path,
                "file_hash": hashlib.sha256(
                    file_path.read_bytes()
                ).hexdigest(),
                "evidence_ids": []
            }

        documents[normalized_path][
            "evidence_ids"
        ].append(evidence_id)

    return list(documents.values())


def synchronize_document_hashes(
    client,
    claim_id: str,
    documents: list[dict]
) -> None:
    """Refresh hashes without replacing document nodes."""

    for document in documents:

        rows = client.query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:SUPPORTED_BY]->(e:Evidence)
                  -[:SOURCE]->(d:Document)

            WHERE e.claim_id = c.claim_id
              AND d.claim_id = c.claim_id
              AND e.source_type = 'pdf'
              AND e.evidence_id IN $evidence_ids
              AND d.source_path = $source_path
              AND (c)-[:HAS_DOCUMENT]->(d)

            RETURN DISTINCT
                d.document_id AS document_id

        """, {
            "claim_id": claim_id,
            "evidence_ids": document["evidence_ids"],
            "source_path": document["source_path"]
        })

        if not rows:
            # No existing document to synchronize.
            continue

        if len(rows) != 1:
            raise ValueError(
                "Ambiguous document source: "
                + document["source_path"]
            )

        client.query("""
            MATCH (d:Document {
                claim_id: $claim_id,
                document_id: $document_id
            })

            WHERE d.source_path = $source_path

            SET d.file_hash = $file_hash

        """, {
            "claim_id": claim_id,
            "document_id": rows[0]["document_id"],
            "source_path": document["source_path"],
            "file_hash": document["file_hash"]
        })
