import json

from pathlib import Path

from agents.pdf_extractor import PDFExtractor
from agents.document_classifier import DocumentClassifier
from agents.information_extractor import InformationExtractor


ROOT = Path("data/documents")

DIGITAL_DIR = ROOT / "synthetic/digital"

pdf_extractor = PDFExtractor()

classifier = DocumentClassifier()

information_extractor = InformationExtractor()


with open("results/document/ocr_results.json") as f:

    ocr_results = json.load(f)


ocr_lookup = {
    r["filename"]: r["predicted_text"]
    for r in ocr_results
}


samples = [

    (
        "Normal Digital Document",
        "doc-repair_estimate-001-normal.pdf",
        "digital"
    ),

    (
        "Low Quality Scanned Document",
        "doc-repair_estimate-005-normal-scanned.pdf",
        "scanned"
    ),

    (
        "Incomplete Document",
        "doc-repair_estimate-001-incomplete.pdf",
        "digital"
    ),

    (
        "Contradictory Document",
        "doc-repair_estimate-001-contradictory.pdf",
        "digital"
    ),

    (
        "Insurance Policy",
        "doc-insurance_policy-001-normal.pdf",
        "digital"
    )
]


for title, filename, fmt in samples:

    if fmt == "digital":

        text = pdf_extractor.extract(
            DIGITAL_DIR / filename
        )["full_text"]

    else:

        text = ocr_lookup[filename]

    classification = classifier.classify(text)

    result = information_extractor.extract(
        text,
        classification["document_type"]
    )

    print("\n" + "=" * 65)

    print(title.upper())

    print("=" * 65)

    print("Filename:", filename)

    print(json.dumps(
        result,
        indent=4,
        ensure_ascii=False
    ))