import json

from pathlib import Path

from agents.ocr_engine import OCREngine


ROOT = Path("data/documents")

SCANNED_DIR = ROOT / "synthetic/scanned"

with open(
    ROOT / "ground_truth/scanned_ground_truth.json"
) as f:
    ground_truth = json.load(f)


engine = OCREngine(
    language="eng",
    dpi=300,
    psm=6
)

for quality in ["high", "medium", "low"]:

    record = next(
        item for item in ground_truth
        if item["scan_quality"] == quality
    )

    path = SCANNED_DIR / record["filename"]

    result = engine.extract_document(path)

    print("\n" + "=" * 65)
    print("SCAN QUALITY:", quality.upper())
    print("=" * 65)

    print("Filename:", result["filename"])
    print("Status:", result["status"])
    print("Confidence:", result["confidence"])
    print("Word count:", result["word_count"])

    print(
        "Processing time:",
        result["processing_time_seconds"],
        "seconds"
    )

    print("\nEXTRACTED TEXT:")
    print(result["full_text"])

    print("\nEXPECTED FIELDS:")

    print(json.dumps(
        record["expected_fields"],
        indent=4
    ))