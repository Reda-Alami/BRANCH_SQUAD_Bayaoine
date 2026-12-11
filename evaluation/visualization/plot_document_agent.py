"""Generate scientific figures for Document Agent evaluation."""

import json

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[2]

SOURCE = ROOT / "results/document"
OUTPUT = ROOT / "results/figures/document"

OUTPUT.mkdir(parents=True, exist_ok=True)

BLUE = "#2563EB"
GREEN = "#059669"
ORANGE = "#D97706"
GRAY = "#64748B"


plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.titlesize": 15,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "pdf.fonttype": 42
})


def load(name):
    return json.loads(
        (SOURCE / name).read_text(encoding="utf-8")
    )


def save(fig, name, note=None):

    if note:
        fig.text(
            0.5, 0.025, note,
            ha="center",
            fontsize=9,
            color=GRAY
        )

        fig.tight_layout(rect=[0, 0.07, 1, 1])

    else:
        fig.tight_layout()

    for extension in ["png", "pdf"]:

        fig.savefig(
            OUTPUT / f"{name}.{extension}",
            dpi=300,
            bbox_inches="tight"
        )

    plt.close(fig)

    print("Generated:", name)


def grouped_bars(
    labels, series, title, ylabel,
    filename, percentage=False,
    note=None
):

    fig, ax = plt.subplots(figsize=(10, 5.5))

    x = np.arange(len(labels))
    width = 0.72 / len(series)

    maximum = 0

    for i, (name, values, color) in enumerate(series):

        offset = (
            i - (len(series) - 1) / 2
        ) * width

        bars = ax.bar(
            x + offset,
            values,
            width,
            label=name,
            color=color
        )

        maximum = max(maximum, max(values))

        ax.bar_label(
            bars,
            labels=[
                f"{v:.2f}%" if percentage
                else f"{v:g}"
                for v in values
            ],
            padding=4,
            fontsize=9
        )

    ax.set_xticks(x)
    ax.set_xticklabels(labels)

    ax.set_ylabel(ylabel)
    ax.set_title(title)

    ax.set_ylim(0, max(maximum * 1.18, 1))

    ax.legend(
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.10),
        ncol=len(series)
    )

    ax.grid(axis="y", alpha=0.15)

    save(fig, filename, note)


pdf = load("pdf_extraction_metrics.json")

ocr = load("ocr_metrics.json")

classifier = load("classification_metrics.json")

baseline = load(
    "baseline/information_extraction_metrics.json"
)

extraction = load(
    "information_extraction_metrics.json"
)

pipeline = load("end_to_end_metrics.json")

tests = load("document_agent_tests.json")

robustness = load("robustness_tests.json")


# ===================================================
# 01 — PDF format detection
# ===================================================

formats = pdf["predicted_formats"]

fig, ax = plt.subplots(figsize=(8, 5))

bars = ax.bar(
    ["Digital PDF", "Scanned PDF"],
    [formats["digital"], formats["scanned"]],
    color=[BLUE, GREEN],
    width=0.5
)

ax.bar_label(bars, padding=5)

ax.set_ylabel("Documents")
ax.set_ylim(0, max(formats.values()) * 1.25)

ax.set_title("Document Agent — PDF Format Detection")

ax.grid(axis="y", alpha=0.15)

save(
    fig,
    "01_pdf_format_detection",
    note=(
        f"Correct format predictions: "
        f"{pdf['correct_format_predictions']}/"
        f"{pdf['total_documents']}"
    )
)


# ===================================================
# 02 — OCR errors by scan quality
# ===================================================

qualities = ["high", "medium", "low"]

grouped_bars(
    ["High", "Medium", "Low"],
    [
        (
            "CER",
            [
                ocr["by_quality"][q]["cer_micro"] * 100
                for q in qualities
            ],
            BLUE
        ),
        (
            "WER",
            [
                ocr["by_quality"][q]["wer_micro"] * 100
                for q in qualities
            ],
            ORANGE
        )
    ],
    "OCR — Error Rates by Scan Quality",
    "Error rate (%)",
    "02_ocr_error_rates",
    percentage=True,
    note="45 scanned PDFs; 15 documents per quality level."
)


# ===================================================
# 03 — Document classification confusion matrix
# ===================================================

classes = [
    "repair_estimate",
    "accident_statement",
    "accident_report",
    "insurance_policy"
]

labels = [
    "Repair estimate",
    "Accident statement",
    "Accident report",
    "Insurance policy"
]

confusion = classifier["confusion_matrix"]

matrix = np.array([
    [
        confusion.get(actual, {}).get(predicted, 0)
        for predicted in classes
    ]
    for actual in classes
])

assert matrix.sum() == classifier["overall"]["documents"]

fig, ax = plt.subplots(figsize=(8, 7))

heatmap = ax.imshow(matrix, cmap="Blues")

for i in range(len(classes)):
    for j in range(len(classes)):

        value = matrix[i, j]

        ax.text(
            j, i, str(value),
            ha="center",
            va="center",
            fontsize=14,
            color=(
                "white"
                if value > matrix.max() / 2
                else "black"
            )
        )

ax.set_xticks(range(len(classes)))
ax.set_yticks(range(len(classes)))

ax.set_xticklabels(
    labels, rotation=25, ha="right"
)

ax.set_yticklabels(labels)

ax.set_xlabel("Predicted document type")
ax.set_ylabel("Actual document type")

ax.set_title("Document Classification — Confusion Matrix")

fig.colorbar(heatmap, ax=ax, shrink=0.8)

save(
    fig,
    "03_document_classification",
    note="Rule-Based NLP — 90 synthetic documents."
)


# ===================================================
# 04 — Baseline versus optimized extraction
# ===================================================

keys = [
    "field_extraction_accuracy",
    "exact_document_match_rate"
]

grouped_bars(
    ["Field accuracy", "Exact document match"],
    [
        (
            "Baseline",
            [baseline["overall"][k] * 100 for k in keys],
            GRAY
        ),
        (
            "Optimized",
            [extraction["overall"][k] * 100 for k in keys],
            GREEN
        )
    ],
    "Information Extraction — Before and After Optimization",
    "Accuracy (%)",
    "04_extraction_optimization",
    percentage=True,
    note="Both versions evaluated on the same corpus."
)


# ===================================================
# 05 — Extraction accuracy by document quality
# ===================================================

quality_keys = [
    "digital", "high", "medium", "low"
]

quality_labels = [
    "Digital", "High scan",
    "Medium scan", "Low scan"
]

quality = extraction["by_quality"]

grouped_bars(
    quality_labels,
    [
        (
            "Field accuracy",
            [
                quality[q]["field_extraction_accuracy"] * 100
                for q in quality_keys
            ],
            BLUE
        ),
        (
            "Exact document match",
            [
                quality[q]["exact_document_match_rate"] * 100
                for q in quality_keys
            ],
            GREEN
        )
    ],
    "Information Extraction — Accuracy by Quality",
    "Accuracy (%)",
    "05_extraction_by_quality",
    percentage=True,
    note="45 digital PDFs and 15 scans per quality level."
)


# ===================================================
# 06 — Field-level extraction accuracy
# ===================================================

fields = sorted(
    extraction["by_field"].items(),
    key=lambda item: item[1]["accuracy"]
)

labels = [
    name.replace("_", " ").title()
    for name, _ in fields
]

values = [
    item["accuracy"] * 100
    for _, item in fields
]

fig, ax = plt.subplots(figsize=(10, 8))

bars = ax.barh(
    labels,
    values,
    color=[
        GREEN if v == 100 else ORANGE
        for v in values
    ],
    height=0.65
)

for bar, (_, item) in zip(bars, fields):

    ax.text(
        bar.get_width() + 0.8,
        bar.get_y() + bar.get_height() / 2,
        f"{item['correct']}/{item['total']}",
        va="center",
        fontsize=9
    )

ax.set_xlim(0, 115)
ax.set_xticks(np.arange(0, 101, 20))

ax.set_xlabel("Field extraction accuracy (%)")

ax.set_title("Information Extraction — Field-Level Accuracy")

ax.invert_yaxis()

ax.grid(axis="x", alpha=0.15)

save(
    fig,
    "06_field_extraction_accuracy",
    note="666 correct field values out of 690 annotated fields."
)


# ===================================================
# 07 — Anomaly detection metrics
# ===================================================

overall = extraction["overall"]

missing = overall["missing_field_detection"]
contradictions = overall["contradiction_detection"]

keys = ["precision", "recall", "f1_score"]

grouped_bars(
    ["Precision", "Recall", "F1-score"],
    [
        (
            "Missing fields",
            [missing[k] * 100 for k in keys],
            BLUE
        ),
        (
            "Document contradictions",
            [contradictions[k] * 100 for k in keys],
            GREEN
        )
    ],
    "Document Agent — Anomaly Detection",
    "Score (%)",
    "07_anomaly_detection",
    percentage=True,
    note="Document-level anomaly tasks, not global fraud detection."
)


# ===================================================
# 08 — Document processing latency
# ===================================================

digital = pipeline["by_format"]["digital"]

scanned = pipeline["by_format"]["scanned"]

values = [
    digital["mean_processing_time_seconds"] * 1000,
    scanned["mean_processing_time_seconds"] * 1000,
    pipeline["overall"]["mean_processing_time_seconds"] * 1000
]

fig, ax = plt.subplots(figsize=(9, 5.5))

bars = ax.bar(
    ["Digital PDF", "Scanned PDF", "Overall"],
    values,
    color=[BLUE, ORANGE, GREEN],
    width=0.6
)

ax.set_yscale("log")

ax.bar_label(
    bars,
    labels=[f"{v:.2f} ms" for v in values],
    padding=5
)

ax.set_ylim(min(values) / 2, max(values) * 2.5)

ax.set_ylabel("Mean processing latency (ms, log scale)")

ax.set_title("Document Agent — End-to-End Processing Latency")

ax.grid(axis="y", alpha=0.15)

save(
    fig,
    "08_document_processing_latency",
    note="Includes OCR where required; excludes Neo4j."
)


# ===================================================
# 09 — Processing outcomes by document quality
# ===================================================

success = [
    pipeline["by_quality"][q]["status_distribution"]
    .get("success", 0)
    for q in quality_keys
]

review = [
    pipeline["by_quality"][q]["status_distribution"]
    .get("needs_human_review", 0)
    for q in quality_keys
]

fig, ax = plt.subplots(figsize=(10, 5.5))

bars_success = ax.bar(
    quality_labels,
    success,
    label="Success",
    color=GREEN
)

bars_review = ax.bar(
    quality_labels,
    review,
    bottom=success,
    label="Human review",
    color=ORANGE
)

for bars in [bars_success, bars_review]:

    ax.bar_label(
        bars,
        label_type="center",
        color="white",
        fontweight="bold"
    )

ax.set_ylabel("Documents")
ax.set_title("Document Agent — Processing Outcomes by Quality")

ax.legend(frameon=False)

ax.set_ylim(
    0,
    max(a + b for a, b in zip(success, review)) * 1.2
)

ax.grid(axis="y", alpha=0.15)

save(
    fig,
    "09_document_processing_outcomes",
    note=f"Total: {sum(success)} success, {sum(review)} human review."
)


# ===================================================
# 10 — Evidence generation by quality
# ===================================================

values = [
    pipeline["by_quality"][q]["total_evidences"]
    for q in quality_keys
]

assert sum(values) == pipeline["overall"]["total_evidences"]

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    quality_labels,
    values,
    color=[BLUE, GREEN, GREEN, ORANGE],
    width=0.6
)

ax.bar_label(bars, padding=4)

ax.set_ylabel("Structured evidence items")
ax.set_ylim(0, max(values) * 1.25)

ax.set_title("Document Agent — Evidence Generation")

ax.grid(axis="y", alpha=0.15)

save(
    fig,
    "10_document_evidence_generation",
    note=(
        "Total evidence: "
        f"{pipeline['overall']['total_evidences']}"
        " — digital group contains 45 documents; "
        "each scan group contains 15."
    )
)


# ===================================================
# 11 — Functional and robustness tests
# ===================================================

passed_integration = sum(
    item["passed"] is True
    for item in tests
)

labels = [
    "Agent integration tests",
    "Robustness tests",
    "Expected anomalies referred"
]

passed = [
    passed_integration,
    robustness["passed"],
    pipeline["overall"]["expected_anomalies_referred"]
]

totals = [
    len(tests),
    robustness["total_tests"],
    pipeline["overall"]["expected_anomaly_documents"]
]

fig, ax = plt.subplots(figsize=(9, 4.8))

bars = ax.barh(
    labels,
    passed,
    color=GREEN,
    height=0.55
)

for bar, count, total in zip(bars, passed, totals):

    ax.text(
        count + 0.35,
        bar.get_y() + bar.get_height() / 2,
        f"{count}/{total}",
        va="center"
    )

ax.set_xlim(0, max(totals) * 1.25)

ax.set_xlabel("Passed tests / correctly referred cases")

ax.set_title("Document Agent — Functional Validation")

ax.invert_yaxis()

ax.grid(axis="x", alpha=0.15)

save(
    fig,
    "11_document_robustness",
    note="Separate validation experiments; counts are not additive."
)


print("\n" + "=" * 65)
print("DOCUMENT AGENT VISUALIZATION COMPLETED")
print("=" * 65)

print("Documents:", pipeline["overall"]["documents"])

print(
    "Classification accuracy:",
    classifier["overall"]["accuracy"]
)

print(
    "Field accuracy:",
    extraction["overall"]["field_extraction_accuracy"]
)

print("Evidence items:", pipeline["overall"]["total_evidences"])

print("Integration tests:", passed_integration, "/", len(tests))

print(
    "Robustness tests:",
    robustness["passed"], "/", robustness["total_tests"]
)

print("Figures:", OUTPUT)
