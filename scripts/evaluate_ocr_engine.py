import json
import re
import unicodedata

from pathlib import Path
from statistics import mean, median

from agents.pdf_extractor import PDFExtractor
from agents.ocr_engine import OCREngine


ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = ROOT / "data/documents"

DIGITAL_DIR = DATA_DIR / "synthetic/digital"

SCANNED_DIR = DATA_DIR / "synthetic/scanned"

RESULTS_DIR = ROOT / "results/document"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)


with open(
    DATA_DIR / "ground_truth/scanned_ground_truth.json"
) as f:

    ground_truth = json.load(f)


pdf_extractor = PDFExtractor()

ocr_engine = OCREngine(
    language="eng",
    dpi=300,
    psm=6,
    min_confidence=0.60
)


# ---------------------------------------
# Text normalization
# ---------------------------------------

def normalize_text(text):

    text = unicodedata.normalize("NFC", text)

    text = re.sub(r"\s+", " ", text)

    return text.strip()


# ---------------------------------------
# Levenshtein distance
# ---------------------------------------

def levenshtein_distance(reference, prediction):

    previous = list(range(len(prediction) + 1))

    for i, ref_token in enumerate(reference, start=1):

        current = [i]

        for j, pred_token in enumerate(
            prediction,
            start=1
        ):

            substitution = (
                previous[j - 1]
                + int(ref_token != pred_token)
            )

            deletion = previous[j] + 1

            insertion = current[j - 1] + 1

            current.append(
                min(
                    substitution,
                    deletion,
                    insertion
                )
            )

        previous = current

    return previous[-1]


# ---------------------------------------
# OCR evaluation
# ---------------------------------------

records = []

for index, record in enumerate(
    ground_truth,
    start=1
):

    digital_path = (
        DIGITAL_DIR / record["source_document"]
    )

    scanned_path = (
        SCANNED_DIR / record["filename"]
    )

    reference_result = pdf_extractor.extract(
        digital_path
    )

    assert reference_result["status"] == "success"

    reference_text = normalize_text(
        reference_result["full_text"]
    )

    assert reference_text

    ocr_result = ocr_engine.extract_document(
        scanned_path
    )

    predicted_text = normalize_text(
        ocr_result["full_text"]
    )

    # Character-level evaluation
    char_errors = levenshtein_distance(
        reference_text,
        predicted_text
    )

    cer = char_errors / len(reference_text)

    # Word-level evaluation
    reference_words = reference_text.split()
    predicted_words = predicted_text.split()

    word_errors = levenshtein_distance(
        reference_words,
        predicted_words
    )

    wer = word_errors / len(reference_words)

    evaluation = {
        "filename": record["filename"],
        "scan_quality": record["scan_quality"],
        "document_type": record["expected_fields"][
            "document_type"
        ],
        "status": ocr_result["status"],
        "confidence": ocr_result["confidence"],
        "reference_characters": len(reference_text),
        "character_errors": char_errors,
        "reference_words": len(reference_words),
        "word_errors": word_errors,
        "cer": round(cer, 6),
        "wer": round(wer, 6),
        "processing_time_seconds":
            ocr_result["processing_time_seconds"],
        "reference_text": reference_text,
        "predicted_text": predicted_text
    }

    records.append(evaluation)

    print(
        f"[{index:02d}/{len(ground_truth)}] "
        f"{record['scan_quality']:6s} | "
        f"CER: {cer:.2%} | "
        f"WER: {wer:.2%} | "
        f"Confidence: {ocr_result['confidence']:.2%} | "
        f"Time: {ocr_result['processing_time_seconds']:.2f}s"
    )

    # Progressive backup
    partial_path = RESULTS_DIR / "ocr_results.partial.json"
    temp_path = partial_path.with_suffix(".tmp")

    temp_path.write_text(
        json.dumps(records, indent=4, ensure_ascii=False)
    )

    temp_path.replace(partial_path)


# ---------------------------------------
# Aggregate metrics
# ---------------------------------------

def calculate_metrics(items):

    return {
        "documents": len(items),

        "successful_documents": sum(
            r["status"] == "success"
            for r in items
        ),

        "human_review_documents": sum(
            r["status"] == "needs_human_review"
            for r in items
        ),

        "cer_micro": round(
            sum(r["character_errors"] for r in items)
            / sum(r["reference_characters"] for r in items),
            6
        ),

        "wer_micro": round(
            sum(r["word_errors"] for r in items)
            / sum(r["reference_words"] for r in items),
            6
        ),

        "mean_document_cer": round(
            mean(r["cer"] for r in items),
            6
        ),

        "mean_document_wer": round(
            mean(r["wer"] for r in items),
            6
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
        ),

        "median_processing_time_seconds": round(
            median(
                r["processing_time_seconds"]
                for r in items
            ),
            6
        ),

        "total_processing_time_seconds": round(
            sum(
                r["processing_time_seconds"]
                for r in items
            ),
            6
        )
    }


metrics = {
    "engine": "Tesseract 5.5.5",
    "language": "eng",
    "dpi": 300,
    "psm": 6,
    "confidence_threshold": 0.60,

    "overall": calculate_metrics(records),

    "by_quality": {
        quality: calculate_metrics([
            record for record in records
            if record["scan_quality"] == quality
        ])
        for quality in ["high", "medium", "low"]
    }
}


# Identify the worst OCR results
worst_documents = sorted(
    records,
    key=lambda r: r["cer"],
    reverse=True
)[:5]


assert len(records) == 45


for filename, content in {
    "ocr_metrics.json": metrics,
    "ocr_results.json": records,
    "ocr_worst_documents.json": worst_documents
}.items():

    with open(RESULTS_DIR / filename, "w") as f:

        json.dump(
            content,
            f,
            indent=4,
            ensure_ascii=False
        )


partial_path.unlink(missing_ok=True)


print("\n" + "=" * 70)

print("FINAL OCR EVALUATION")

print("=" * 70)

print(json.dumps(metrics, indent=4))

print("\nAll OCR evaluation results saved!")