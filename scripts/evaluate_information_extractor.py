import json

from pathlib import Path
from collections import defaultdict
from statistics import mean

from agents.pdf_extractor import PDFExtractor
from agents.document_classifier import DocumentClassifier
from agents.information_extractor import InformationExtractor


ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = ROOT / "data/documents"

GT_DIR = DATA_DIR / "ground_truth"

RESULTS_DIR = ROOT / "results/document"


pdf_extractor = PDFExtractor()

classifier = DocumentClassifier()

information_extractor = InformationExtractor()


# ---------------------------------------
# Load ground truth and cached OCR results
# ---------------------------------------

def load_json(path):

    with open(path) as f:
        return json.load(f)


digital_gt = load_json(
    GT_DIR / "digital_ground_truth.json"
)

scanned_gt = load_json(
    GT_DIR / "scanned_ground_truth.json"
)

ocr_results = load_json(
    RESULTS_DIR / "ocr_results.json"
)


ocr_lookup = {
    record["filename"]: record
    for record in ocr_results
}


# ---------------------------------------
# Field comparison
# ---------------------------------------

def values_equal(expected, predicted):

    if expected is None or predicted is None:

        return expected is predicted

    if isinstance(expected, (float, int)):

        if not isinstance(predicted, (float, int)):
            return False

        return abs(expected - predicted) <= 0.01

    if isinstance(expected, list):

        if not isinstance(predicted, list):
            return False

        return sorted(expected) == sorted(predicted)

    return expected == predicted


# ---------------------------------------
# Evaluate documents
# ---------------------------------------

records = []

field_statistics = defaultdict(
    lambda: {
        "total": 0,
        "correct": 0
    }
)


for document_format, ground_truth in [
    ("digital", digital_gt),
    ("scanned", scanned_gt)
]:

    for record in ground_truth:

        filename = record["filename"]

        expected_fields = dict(
            record["expected_fields"]
        )

        if document_format == "digital":

            path = (
                DATA_DIR
                / "synthetic/digital"
                / filename
            )

            extraction = pdf_extractor.extract(path)

            text = extraction["full_text"]

        else:

            text = ocr_lookup[filename][
                "predicted_text"
            ]

        classification = classifier.classify(text)

        extraction = information_extractor.extract(
            text,
            classification["document_type"]
        )

        predicted_fields = extraction["fields"]

        # Also evaluate absence of optional amounts
        if expected_fields["document_type"] == "repair_estimate":

            expected_fields.setdefault(
                "declared_amount", None
            )

        field_results = []

        for field, expected_value in expected_fields.items():

            predicted_value = predicted_fields.get(
                field
            )

            correct = values_equal(
                expected_value,
                predicted_value
            )

            field_statistics[field]["total"] += 1

            field_statistics[field]["correct"] += int(
                correct
            )

            field_results.append({
                "field": field,
                "expected": expected_value,
                "predicted": predicted_value,
                "correct": correct
            })

        # Missing fields
        expected_missing = set(
            record.get("missing_fields", [])
        )

        predicted_missing = set(
            extraction["missing_fields"]
        )

        # Contradiction types
        expected_contradictions = {
            item["type"]
            for item in record.get(
                "contradictions", []
            )
        }

        predicted_contradictions = {
            item["type"]
            for item in extraction["contradictions"]
        }

        correct_fields = sum(
            item["correct"]
            for item in field_results
        )

        invalid_fields = extraction["invalid_fields"]

        result = {

            "filename": filename,

            "format": document_format,

            "scan_quality": record.get(
                "scan_quality", "digital"
            ),

            "variant": record["variant"],

            "document_type": expected_fields[
                "document_type"
            ],

            "status": extraction["status"],

            "total_fields": len(field_results),

            "correct_fields": correct_fields,

            "exact_match": (
                correct_fields == len(field_results)
            ),

            "field_results": field_results,

            "missing_fields": {
                "expected": sorted(expected_missing),
                "predicted": sorted(predicted_missing),

                "tp": len(
                    expected_missing & predicted_missing
                ),

                "fp": len(
                    predicted_missing - expected_missing
                ),

                "fn": len(
                    expected_missing - predicted_missing
                )
            },

            "contradictions": {
                "expected": sorted(
                    expected_contradictions
                ),

                "predicted": sorted(
                    predicted_contradictions
                ),

                "tp": len(
                    expected_contradictions
                    & predicted_contradictions
                ),

                "fp": len(
                    predicted_contradictions
                    - expected_contradictions
                ),

                "fn": len(
                    expected_contradictions
                    - predicted_contradictions
                )
            },

            "invalid_fields": invalid_fields,

            "processing_time_seconds": extraction[
                "processing_time_seconds"
            ]
        }

        records.append(result)

        print(
            f"[{len(records):02d}/90] "
            f"{document_format:7s} | "
            f"{record['variant']:13s} | "
            f"Fields: {correct_fields}/"
            f"{len(field_results)} | "
            f"{extraction['status']}"
        )


# ---------------------------------------
# Precision, Recall and F1-Score
# ---------------------------------------

def detection_metrics(items, key):

    tp = sum(r[key]["tp"] for r in items)

    fp = sum(r[key]["fp"] for r in items)

    fn = sum(r[key]["fn"] for r in items)

    precision = (
        tp / (tp + fp)
        if tp + fp else None
    )

    recall = (
        tp / (tp + fn)
        if tp + fn else None
    )

    if precision is None or recall is None:
        f1 = None

    elif precision + recall == 0:
        f1 = 0.0

    else:
        f1 = (
            2 * precision * recall
            / (precision + recall)
        )

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,

        "precision": (
            round(precision, 6)
            if precision is not None
            else None
        ),

        "recall": (
            round(recall, 6)
            if recall is not None
            else None
        ),

        "f1_score": (
            round(f1, 6)
            if f1 is not None
            else None
        )
    }


# ---------------------------------------
# Aggregate evaluation metrics
# ---------------------------------------

def calculate_metrics(items):

    total_fields = sum(
        r["total_fields"] for r in items
    )

    correct_fields = sum(
        r["correct_fields"] for r in items
    )

    exact_matches = sum(
        r["exact_match"] for r in items
    )

    human_review = sum(
        r["status"] == "needs_human_review"
        for r in items
    )

    return {

        "documents": len(items),

        "total_fields": total_fields,

        "correct_fields": correct_fields,

        "incorrect_fields": (
            total_fields - correct_fields
        ),

        "field_extraction_accuracy": round(
            correct_fields / total_fields, 6
        ),

        "exact_document_matches": exact_matches,

        "exact_document_match_rate": round(
            exact_matches / len(items), 6
        ),

        "human_review_documents": human_review,

        "human_review_rate": round(
            human_review / len(items), 6
        ),

        "documents_with_invalid_fields": sum(
            bool(r["invalid_fields"])
            for r in items
        ),

        "missing_field_detection": detection_metrics(
            items,
            "missing_fields"
        ),

        "contradiction_detection": detection_metrics(
            items,
            "contradictions"
        ),

        "mean_processing_time_seconds": round(
            mean(
                r["processing_time_seconds"]
                for r in items
            ),
            6
        )
    }


# ---------------------------------------
# Final report
# ---------------------------------------

assert len(records) == 90


metrics = {

    "method": "Rule-Based NLP and Regex",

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

    "by_variant": {
        variant: calculate_metrics([
            r for r in records
            if r["variant"] == variant
        ])
        for variant in [
            "normal",
            "incomplete",
            "contradictory"
        ]
    },

    "by_field": {
        field: {
            **statistics,

            "accuracy": round(
                statistics["correct"]
                / statistics["total"],
                6
            )
        }

        for field, statistics
        in field_statistics.items()
    }
}


errors = [
    record for record in records
    if not record["exact_match"]
]


for filename, content in {

    "information_extraction_metrics.json": metrics,

    "information_extraction_results.json": records,

    "information_extraction_errors.json": errors

}.items():

    with open(RESULTS_DIR / filename, "w") as f:

        json.dump(
            content,
            f,
            indent=4,
            ensure_ascii=False
        )


print("\n" + "=" * 70)

print("INFORMATION EXTRACTION EVALUATION")

print("=" * 70)

print(json.dumps(metrics, indent=4))

print("\nDocuments with extraction errors:", len(errors))

print("\nAll information extraction results saved!")