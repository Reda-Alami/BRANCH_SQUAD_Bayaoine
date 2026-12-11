import json
from pathlib import Path

from src.graph.graph_builder import validate_evidence_store


OUTPUT_DIR = Path("data/generated/r04-fixtures")


def create_document_evidence(
    claim_id,
    index,
    document_type,
    field,
    value,
    confidence=0.99,
    document_name=None
):
    """Create a synthetic document and its extracted evidence."""

    document_dir = OUTPUT_DIR / "documents" / claim_id
    document_dir.mkdir(parents=True, exist_ok=True)

    document_name = document_name or f"{document_type}.txt"

    document_path = document_dir / document_name

    # Preserve multiple facts when testing the same source.
    content = (
        f"{field}: {value}\n"
    )

    with document_path.open("a", encoding="utf-8") as file:
        file.write(content)

    return {
        "evidence_id": f"ev-pdf-document-fact-{index:03d}",
        "source_type": "pdf",
        "source_ref": (
            f"{document_path.as_posix()}#fact-{index}"
        ),
        "claim": f"{field}: {value}",
        "confidence": confidence,
        "attributes": {
            "document_type": document_type,
            "fact_type": field,
            "fact_value": value,
            "same_claim_context_confirmed": True,
            "is_synthetic": True,
            "is_mock": True
        }
    }


def create_store(claim_id, facts):
    """Create a schema-compatible document test fixture."""

    document_dir = OUTPUT_DIR / "documents" / claim_id

    # Reset only the generated test documents.
    if document_dir.exists():
        for path in document_dir.glob("*.txt"):
            path.unlink()

    evidences = [
        create_document_evidence(
            claim_id,
            index,
            **fact
        )
        for index, fact in enumerate(facts, start=1)
    ]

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
                "Synthetic R04 test fixture",
                "Fraud assessment pending"
            ]
        }
    }


def fact(
    document_type,
    field,
    value,
    confidence=0.99,
    document_name=None
):
    """Define a synthetic document fact."""

    return {
        "document_type": document_type,
        "field": field,
        "value": value,
        "confidence": confidence,
        "document_name": document_name
    }


def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    scenarios = {

        "CLM-R04-001": [
            fact("repair_estimate", "vehicle_reference", "VC-01"),
            fact("accident_report", "vehicle_reference", "VC-01")
        ],

        "CLM-R04-002": [
            fact("repair_estimate", "vehicle_reference", "VC-01"),
            fact("accident_report", "vehicle_reference", "VC-02")
        ],

        "CLM-R04-003": [
            fact("repair_estimate", "vehicle_reference", "VC-01")
        ],

        "CLM-R04-004": [
            fact("repair_estimate", "vehicle_reference", "VC-01"),
            fact(
                "accident_report",
                "vehicle_reference",
                "VC-02",
                confidence=0.40
            )
        ],

        "CLM-R04-005": [
            fact("repair_estimate", "vehicle_reference", "VC-01"),
            fact("accident_report", "incident_date", "2026-11-17")
        ],

        "CLM-R04-006": [
            fact("repair_estimate", "incident_date", "2026-11-17"),
            fact("accident_report", "incident_date", "2026-11-20")
        ],

        "CLM-R04-007": [
            fact("accident_report", "vehicle_reference", "VC-01"),
            fact("accident_report", "vehicle_reference", "VC-02")
        ]
    }

    total_evidences = 0
    total_documents = 0

    for claim_id, facts in scenarios.items():

        store = create_store(claim_id, facts)

        validate_evidence_store(store)

        documents = {
            evidence["source_ref"].split("#")[0]
            for evidence in store["evidences"]
        }

        assert all(
            Path(document).is_file()
            for document in documents
        )

        path = OUTPUT_DIR / f"{claim_id}.json"

        path.write_text(
            json.dumps(store, indent=4),
            encoding="utf-8"
        )

        total_evidences += len(store["evidences"])
        total_documents += len(documents)

        print(
            f"{claim_id} | "
            f"Evidences: {len(store['evidences'])} | "
            f"Documents: {len(documents)} | "
            f"VALIDATED"
        )

    print("-" * 60)
    print(f"Generated fixtures: {len(scenarios)}")
    print(f"Total evidences: {total_evidences}")
    print(f"Total documents: {total_documents}")
    print("R04 fixture generation: PASSED")


if __name__ == "__main__":
    main()