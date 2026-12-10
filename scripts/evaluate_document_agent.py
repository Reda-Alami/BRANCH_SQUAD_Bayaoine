import json

from pathlib import Path
from collections import Counter
from statistics import mean, median
from time import perf_counter

from agents.document_agent import DocumentAgent


ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = ROOT / "data/documents"

RESULTS_DIR = ROOT / "results/document"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)

agent = DocumentAgent()

records = []

start_time = perf_counter()


def load_json(path):

    with open(path) as f:
        return json.load(f)


def save_json(path, content):

    temporary_path = path.with_suffix(".tmp")

    temporary_path.write_text(
        json.dumps(
            content,
            indent=4,
            ensure_ascii=False
        )
    )

    temporary_path.replace(path)


def equal_values(expected, predicted):

    if isinstance(expected, list):

        return (
            isinstance(predicted, list)
            and sorted(expected) == sorted(predicted)
        )

    return expected == predicted


for document_format in ["digital", "scanned"]:

    ground_truth = load_json(
        DATA_DIR
        / "ground_truth"
        / f"{document_format}_ground_truth.json"
    )

    for item in ground_truth:

        expected = dict(item["expected_fields"])

        if expected["document_type"] == "repair_estimate":

            expected.setdefault("declared_amount", None)

        path = (
            DATA_DIR
            / "synthetic"
            / document_format
            / item["filename"]
        )

        result = agent.process(
            file_path=path,
            expected_claim_id=expected["claim_id"],
            expected_policy_id=expected["policy_id"]
        )

        predicted = result["fields"]

        field_errors = []

        for field, expected_value in expected.items():

            predicted_value = predicted.get(field)

            if not equal_values(
                expected_value,
                predicted_value
            ):

                field_errors.append({
                    "field": field,
                    "expected": expected_value,
                    "predicted": predicted_value
                })

        schema_valid = True

        schema_errors = []

        for evidence in result["evidences"]:

            try:

                agent.evidence_builder.validate_evidence(
                    evidence
                )

            except Exception as error:

                schema_valid = False

                schema_errors.append(str(error))

        evidence_ids = [
            evidence["evidence_id"]
            for evidence in result["evidences"]
        ]

        unique_ids = (
            len(evidence_ids)
            == len(set(evidence_ids))
        )

        identity_safe = (
            result["ownership_verified"]
            or not result["evidences"]
        )

        expected_review = item["variant"] in {
            "incomplete",
            "contradictory"
        }

        actual_review = (
            result["status"] == "needs_human_review"
        )

        record = {
            "filename": item["filename"],
            "format": document_format,
            "scan_quality": item.get(
                "scan_quality", "digital"
            ),
            "variant": item["variant"],
            "status": result["status"],
            "expected_review": expected_review,
            "actual_review": actual_review,
            "total_fields": len(expected),
            "correct_fields": (
                len(expected) - len(field_errors)
            ),
            "field_errors": field_errors,
            "exact_match": not field_errors,
            "classification_correct": (
                result["document_type"]
                == expected["document_type"]
            ),
            "ownership_verified":
                result["ownership_verified"],
            "identity_safe": identity_safe,
            "evidence_count": len(result["evidences"]),
            "schema_valid": schema_valid,
            "schema_errors": schema_errors,
            "unique_evidence_ids": unique_ids,
            "consistency": result["consistency"],
            "errors": result["errors"],
            "processing_time_seconds":
                result["processing_time_seconds"]
        }

        records.append(record)

        print(
            f"[{len(records):02d}/90] "
            f"{record['scan_quality']:7s} | "
            f"Fields: {record['correct_fields']}/"
            f"{record['total_fields']} | "
            f"Evidence: {record['evidence_count']} | "
            f"{record['status']} | "
            f"{record['processing_time_seconds']:.3f}s"
        )

        save_json(
            RESULTS_DIR / "end_to_end.partial.json",
            records
        )


def calculate_metrics(items):

    total = len(items)

    total_fields = sum(
        r["total_fields"] for r in items
    )

    correct_fields = sum(
        r["correct_fields"] for r in items
    )

    unsafe_documents = [
        r["filename"]
        for r in items
        if not r["exact_match"]
        and r["status"] == "success"
    ]

    required_reviews = [
        r for r in items
        if r["expected_review"]
    ]

    evidence_documents = [
        r for r in items
        if r["evidence_count"] > 0
    ]

    return {
        "documents": total,

        "total_fields": total_fields,

        "correct_fields": correct_fields,

        "field_extraction_accuracy": round(
            correct_fields / total_fields, 6
        ),

        "exact_document_match_rate": round(
            sum(r["exact_match"] for r in items)
            / total, 6
        ),

        "classification_accuracy": round(
            sum(
                r["classification_correct"]
                for r in items
            ) / total, 6
        ),

        "status_distribution": dict(
            Counter(r["status"] for r in items)
        ),

        "human_review_rate": round(
            sum(r["actual_review"] for r in items)
            / total, 6
        ),

        "expected_anomaly_documents":
            len(required_reviews),

        "expected_anomalies_referred": sum(
            r["actual_review"]
            for r in required_reviews
        ),

        "undetected_erroneous_documents":
            len(unsafe_documents),

        "undetected_erroneous_filenames":
            unsafe_documents,

        "total_evidences": sum(
            r["evidence_count"] for r in items
        ),

        "documents_with_evidences":
            len(evidence_documents),

        "schema_valid_evidence_documents": sum(
            r["schema_valid"]
            for r in evidence_documents
        ),

        "documents_with_schema_errors": sum(
            not r["schema_valid"] for r in items
        ),

        "documents_with_duplicate_evidence_ids": sum(
            not r["unique_evidence_ids"]
            for r in items
        ),

        "unsafe_document_associations": sum(
            not r["identity_safe"]
            for r in items
        ),

        "mean_processing_time_seconds": round(
            mean(
                r["processing_time_seconds"]
                for r in items
            ), 6
        ),

        "median_processing_time_seconds": round(
            median(
                r["processing_time_seconds"]
                for r in items
            ), 6
        )
    }


assert len(records) == 90

metrics = {
    "pipeline": "VeriClaim Document Agent",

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
            "digital", "high", "medium", "low"
        ]
    },

    "total_evaluation_time_seconds": round(
        perf_counter() - start_time, 6
    )
}

save_json(
    RESULTS_DIR / "end_to_end_metrics.json",
    metrics
)

save_json(
    RESULTS_DIR / "end_to_end_results.json",
    records
)

save_json(
    RESULTS_DIR / "end_to_end_errors.json",
    [
        r for r in records
        if not r["exact_match"]
        or not r["schema_valid"]
        or not r["identity_safe"]
    ]
)

(RESULTS_DIR / "end_to_end.partial.json").unlink(
    missing_ok=True
)

print("\n" + "=" * 65)

print("FINAL END-TO-END DOCUMENT AGENT EVALUATION")

print("=" * 65)

print(json.dumps(metrics, indent=4))

print("\nEvaluation results saved successfully!")
