import json

from pathlib import Path
from collections import Counter
from statistics import mean

from agents.pdf_extractor import PDFExtractor


extractor = PDFExtractor()

DATA_DIR = Path("data/documents/synthetic")

RESULTS_DIR = Path("results/document")

RESULTS_DIR.mkdir(parents=True, exist_ok=True)

records = []

for expected_format in ["digital", "scanned"]:

    files = sorted(
        (DATA_DIR / expected_format).glob("*.pdf")
    )

    for path in files:

        result = extractor.extract(path)

        correct = (
            result["document_format"] == expected_format
            and result["status"] != "error"
        )

        records.append({
            "filename": path.name,
            "expected_format": expected_format,
            "predicted_format": result["document_format"],
            "correct": correct,
            "status": result["status"],
            "ocr_required": result["ocr_required"],
            "processing_time_seconds":
                result["processing_time_seconds"]
        })

total = len(records)

assert total == 90

correct_count = sum(
    record["correct"]
    for record in records
)

metrics = {
    "total_documents": total,

    "correct_format_predictions": correct_count,

    "format_detection_accuracy": round(
        correct_count / total, 4
    ),

    "errors": sum(
        r["status"] == "error"
        for r in records
    ),

    "ocr_required": sum(
        r["ocr_required"]
        for r in records
    ),

    "average_processing_time_seconds": round(
        mean(
            r["processing_time_seconds"]
            for r in records
        ),
        6
    ),

    "predicted_formats": dict(
        Counter(
            r["predicted_format"]
            for r in records
        )
    )
}

with open(
    RESULTS_DIR / "pdf_extraction_metrics.json",
    "w"
) as f:

    json.dump(metrics, f, indent=4)

with open(
    RESULTS_DIR / "pdf_extraction_results.json",
    "w"
) as f:

    json.dump(records, f, indent=4)

print(json.dumps(metrics, indent=4))

print("\nEvaluation results saved successfully!")