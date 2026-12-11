import json

from pathlib import Path

from agents.pdf_extractor import PDFExtractor
from agents.document_classifier import DocumentClassifier
from agents.information_extractor import InformationExtractor
from agents.evidence_builder import EvidenceBuilder


path = Path(
    "data/documents/synthetic/digital/"
    "doc-repair_estimate-001-normal.pdf"
)

pdf_extractor = PDFExtractor()

classifier = DocumentClassifier()

information_extractor = InformationExtractor()

builder = EvidenceBuilder()


pdf_result = pdf_extractor.extract(path)

classification = classifier.classify(
    pdf_result["full_text"]
)

extraction = information_extractor.extract(
    pdf_result["full_text"],
    classification["document_type"]
)


result = builder.build(
    extraction_result=extraction,
    file_path=path,

    expected_claim_id=(
        "CLM-DOC-REPAIR_ESTIMATE-001-NORMAL"
    ),

    expected_policy_id=(
        "POL-DOC-REPAIR_ESTIMATE-001-NORMAL"
    ),

    page_number=1,

    extraction_method="digital_pdf"
)


print(json.dumps(
    result,
    indent=4,
    ensure_ascii=False
))


for evidence in result["evidences"]:

    assert builder.validate_evidence(evidence)


assert result["ownership_verified"]

assert result["status"] == "success"

assert len(result["evidences"]) == 7


print("\n" + "=" * 60)

print("EVIDENCE BUILDER VALIDATION")

print("=" * 60)

print("Generated evidences:", len(result["evidences"]))

print(
    "Ownership verified:",
    result["ownership_verified"]
)

print(
    "Consistency:",
    result["consistency"]["status"]
)

print("Evidence schema validation: PASSED")


output_path = Path(
    "results/document/sample_document_evidences.json"
)

output_path.write_text(
    json.dumps(
        result,
        indent=4,
        ensure_ascii=False
    )
)

print("Evidence results saved successfully!")