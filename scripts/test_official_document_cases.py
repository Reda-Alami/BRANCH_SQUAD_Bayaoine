import json

from pathlib import Path

from agents.document_agent import DocumentAgent


agent = DocumentAgent()

DATA_DIR = Path("data/synthetic-dataset")

with open(DATA_DIR / "claims.json") as f:
    claims = json.load(f)


records = []

for claim in claims:

    claim_id = claim["claim_id"]

    policy_id = claim["policy_id"]

    declared_amount = claim["estimated_amount_eur"]

    documents = [
        (DATA_DIR / attachment).resolve()
        for attachment in claim["attachments"]
        if attachment.lower().endswith(
            (".txt", ".pdf")
        )
    ]

    print("\n" + "=" * 65)

    print("CLAIM:", claim_id)

    print("Declared amount:", declared_amount)

    if not documents:

        print("No document attached")

        records.append({
            "claim_id": claim_id,
            "status": "missing_document",
            "evidences": [],
            "consistency": {
                "status": "ambiguous",
                "issues": ["missing_document"]
            }
        })

        continue

    for document in documents:

        result = agent.process(
            file_path=document,

            expected_claim_id=claim_id,

            expected_policy_id=policy_id
        )

        extracted_amount = result["fields"].get(
            "total_amount"
        )

        amount_difference = (
            abs(declared_amount - extracted_amount)
            if extracted_amount is not None
            else None
        )

        print("Document:", document.name)

        print("Status:", result["status"])

        print(
            "Attachment verified:",
            result.get("attachment_link_verified")
        )

        print(
            "Ownership verified:",
            result["ownership_verified"]
        )

        print("Extracted amount:", extracted_amount)

        print("Amount difference:", amount_difference)

        print("Evidence count:", len(result["evidences"]))

        print("Consistency:", result["consistency"])

        assert result["status"] == "success"

        assert result["attachment_link_verified"]

        assert not result["ownership_verified"]

        assert extracted_amount == 1850.0

        assert len(result["evidences"]) == 6

        for evidence in result["evidences"]:

            agent.evidence_builder.validate_evidence(
                evidence
            )

        records.append({
            **result,
            "declared_amount_eur": declared_amount,
            "extracted_amount_eur": extracted_amount,
            "amount_difference_eur": amount_difference
        })


assert len(records) == 4

document_records = [
    r for r in records
    if r["status"] == "success"
]

assert len(document_records) == 3

hashes = {
    record["document_sha256"]
    for record in document_records
}

assert len(hashes) == 1

evidence_ids = [
    evidence["evidence_id"]
    for record in records
    for evidence in record["evidences"]
]

assert len(evidence_ids) == len(set(evidence_ids))


output_path = Path(
    "results/document/official_document_cases.json"
)

output_path.write_text(
    json.dumps(
        records,
        indent=4,
        ensure_ascii=False
    )
)

print("\n" + "=" * 65)

print("OFFICIAL DOCUMENT INTEGRATION")

print("=" * 65)

print("Claims processed:", len(records))

print("Documents processed:", len(document_records))

print("Claims without documents:", 1)

print("Unique document hashes:", len(hashes))

print("Total evidences:", len(evidence_ids))

print("Schema validation: PASSED")

print("Unique evidence IDs: PASSED")

print("Results saved successfully!")