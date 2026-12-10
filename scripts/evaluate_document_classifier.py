import json

from pathlib import Path
from collections import defaultdict
from statistics import mean

from agents.pdf_extractor import PDFExtractor
from agents.document_classifier import DocumentClassifier


ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = ROOT / "data/documents"

GT_DIR = DATA_DIR / "ground_truth"

RESULTS_DIR = ROOT / "results/document"


classifier = DocumentClassifier()

extractor = PDFExtractor()


with open(GT_DIR / "digital_ground_truth.json") as f:

    digital_gt = json.load(f)


with open(GT_DIR / "scanned_ground_truth.json") as f:

    scanned_gt = json.load(f)


with open(RESULTS_DIR / "ocr_results.json") as f:

    ocr_results = json.load(f)


ocr_lookup = {
    record["filename"]: record
    for record in ocr_results
}


records = []


for document_format, ground_truth in [
    ("digital", digital_gt),
    ("scanned", scanned_gt)
]:

    for record in ground_truth:

        filename = record["filename"]

        expected_type = record["expected_fields"][
            "document_type"
        ]

        if document_format == "digital":

            path = (
                DATA_DIR
                / "synthetic/digital"
                / filename
            )

            extraction = extractor.extract(path)

            text = extraction["full_text"]

        else:

            text = ocr_lookup[
                filename
            ]["predicted_text"]

        prediction = classifier.classify(text)

        records.append({
            "filename": filename,

            "format": document_format,

            "scan_quality": record.get(
                "scan_quality", "digital"
            ),

            "expected_type": expected_type,

            "predicted_type": prediction[
                "document_type"
            ],

            "correct": (
                expected_type
                == prediction["document_type"]
            ),

            "confidence": prediction["confidence"],

            "matched_rules": prediction[
                "matched_rules"
            ],

            "status": prediction["status"],

            "processing_time_seconds": prediction[
                "processing_time_seconds"
            ]
        })


def calculate_metrics(items):

    correct = sum(r["correct"] for r in items)

    return {
        "documents": len(items),

        "correct_predictions": correct,

        "accuracy": round(
            correct / len(items), 6
        ),

        "human_review": sum(
            r["status"] == "needs_human_review"
            for r in items
        ),

        "mean_confidence": round(
            mean(r["confidence"] for r in items),
            6
        ),

        "mean_processing_time_seconds": round(
            mean(
                r["processing_time_seconds"]
                for r in items
            ),
            6
        )
    }


confusion_matrix = defaultdict(
    lambda: defaultdict(int)
)

for record in records:

    confusion_matrix[
        record["expected_type"]
    ][
        record["predicted_type"]
    ] += 1


assert len(records) == 90


metrics = {

    "method": "Rule-Based NLP",

    "overall": calculate_metrics(records),

    "by_format": {
        fmt: calculate_metrics([
            r for r in records
            if r["format"] == fmt
        ])
        for fmt in ["digital", "scanned"]
    },

    "by_quality": {
        quality: calculate_metrics([
            r for r in records
            if r["scan_quality"] == quality
        ])
        for quality in [
            "digital",
            "high",
            "medium",
            "low"
        ]
    },

    "confusion_matrix": {
        expected: dict(predictions)
        for expected, predictions
        in confusion_matrix.items()
    }
}


errors = [
    record for record in records
    if not record["correct"]
]


for filename, content in {

    "classification_metrics.json": metrics,

    "classification_results.json": records,

    "classification_errors.json": errors

}.items():

    with open(RESULTS_DIR / filename, "w") as f:

        json.dump(
            content,
            f,
            indent=4,
            ensure_ascii=False
        )


print("\n" + "=" * 65)

print("DOCUMENT CLASSIFICATION EVALUATION")

print("=" * 65)

print(json.dumps(metrics, indent=4))

print("\nMisclassified documents:", len(errors))

print("\nClassification results saved!")