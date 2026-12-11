"""Generate scientific figures for Form Agent evaluation."""

import json

from pathlib import Path
from collections import Counter

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[2]

SOURCE = ROOT / "results/form"

OUTPUT = ROOT / "results/figures/form"

OUTPUT.mkdir(parents=True, exist_ok=True)


plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.titlesize": 15,
    "axes.labelsize": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.titleweight": "bold",
    "savefig.facecolor": "white"
})


BLUE = "#2563EB"
GREEN = "#059669"
ORANGE = "#D97706"
GRAY = "#64748B"


def load_json(name):

    return json.loads(
        (SOURCE / name).read_text()
    )


def save(fig, name):

    fig.tight_layout()

    for extension in ["png", "pdf"]:

        path = OUTPUT / f"{name}.{extension}"

        fig.savefig(
            path,
            dpi=300,
            bbox_inches="tight"
        )

    plt.close(fig)

    print("Generated:", name)


benchmark = load_json(
    "form_benchmark_metrics.json"
)

robustness = load_json(
    "form_robustness_results.json"
)

integration = load_json(
    "form_agent_integration_results.json"
)

builder = load_json(
    "evidence_builder_results.json"
)

architecture = benchmark["environment"]["architecture"]

sample_count = benchmark["processed_claims"]

# ---------------------------------------------------
# Figure 1 — Robustness tests by category
# ---------------------------------------------------

categories = Counter(
    item["category"]
    for item in robustness["results"]
)

passed = Counter(
    item["category"]
    for item in robustness["results"]
    if item["passed"]
)

labels = [
    category.replace("_", " ").title()
    for category in categories
]

totals = list(categories.values())

values = [
    passed[category]
    for category in categories
]

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.barh(
    labels,
    values,
    color=GREEN,
    height=0.6
)

for bar, value, total in zip(bars, values, totals):

    ax.text(
        value + 0.08,
        bar.get_y() + bar.get_height() / 2,
        f"{value}/{total}",
        va="center"
    )

ax.set_xlim(0, max(totals) * 1.3)

ax.set_xlabel("Passed test cases")

ax.set_title(
    "Form Agent — Robustness by Category"
)

ax.invert_yaxis()

ax.grid(axis="x", alpha=0.15)

save(fig, "01_form_robustness")


# ---------------------------------------------------
# Figure 2 — Processing outcomes
# ---------------------------------------------------

distribution = benchmark["status_distribution"]

fig, ax = plt.subplots(figsize=(7, 6))

values = [
    distribution["success"],
    distribution["needs_human_review"]
]

ax.pie(
    values,
    labels=["Success", "Human review required"],
    colors=[GREEN, ORANGE],
    autopct="%1.1f%%",
    startangle=90,
    wedgeprops={
        "width": 0.38,
        "edgecolor": "white"
    },
    pctdistance=0.8
)

ax.text(
    0, 0.06,
    f"{sample_count:,}",
    ha="center",
    fontsize=25,
    fontweight="bold"
)

ax.text(
    0, -0.13,
    "Executions",
    ha="center",
    color=GRAY
)

ax.set_title(
    "Form Agent — Processing Outcomes"
)

fig.text(
    0.5, 0.01,
    "5 distinct claims, 200 repetitions per claim",
    ha="center",
    fontsize=10,
    color=GRAY
)

save(fig, "02_form_processing_outcomes")


# ---------------------------------------------------
# Figure 3 — Latency statistics
# ---------------------------------------------------

latency = benchmark["latency_ms"]

labels = [
    "Min", "Median", "Mean",
    "P95", "P99", "Max"
]

values = [
    latency[key]
    for key in [
        "min", "median", "mean",
        "p95", "p99", "max"
    ]
]

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    labels,
    values,
    color=[BLUE, BLUE, GREEN, BLUE, BLUE, ORANGE],
    width=0.62
)

ax.bar_label(
    bars,
    labels=[f"{v:.3f}" for v in values],
    padding=4
)

ax.set_ylabel("Latency (ms)")

ax.set_ylim(0, max(values) * 1.23)

ax.set_title(
    f"Form Agent — CPU Latency ({architecture})"
)

ax.grid(axis="y", alpha=0.15)

save(fig, "03_form_latency")


# ---------------------------------------------------
# Figure 4 — Per-claim processing latency
# ---------------------------------------------------

per_claim = benchmark["per_claim_latency_ms"]

claims = list(per_claim)

means = [
    per_claim[claim]["mean"]
    for claim in claims
]

p95 = [
    per_claim[claim]["p95"]
    for claim in claims
]

x = np.arange(len(claims))

fig, ax = plt.subplots(figsize=(10, 5))

ax.bar(
    x - 0.18,
    means,
    width=0.36,
    label="Mean",
    color=BLUE
)

ax.bar(
    x + 0.18,
    p95,
    width=0.36,
    label="P95",
    color=GREEN
)

ax.set_xticks(x)

ax.set_xticklabels(claims)

ax.set_ylabel("Latency (ms)")

ax.set_title(
    f"Form Agent — Latency by Claim ({architecture})"
)

ax.legend(frameon=False)

ax.grid(axis="y", alpha=0.15)

save(fig, "04_form_latency_by_claim")


# ---------------------------------------------------
# Figure 5 — Evidence generation
# ---------------------------------------------------

claims = [
    item["claim_id"]
    for item in builder
]

counts = [
    len(item["evidences"])
    for item in builder
]

colors = [
    GREEN if item["status"] == "success"
    else ORANGE
    for item in builder
]

fig, ax = plt.subplots(figsize=(10, 5))

bars = ax.bar(
    claims,
    counts,
    color=colors,
    width=0.6
)

ax.bar_label(bars, padding=4)

ax.set_ylabel("Structured evidence items")

ax.set_ylim(0, max(counts) * 1.25)

ax.set_title(
    "Form Agent — Evidence Generation by Claim"
)

ax.grid(axis="y", alpha=0.15)

fig.text(
    0.5, 0.01,
    f"Total structured evidence: {sum(counts)}",
    ha="center",
    color=GRAY
)

save(fig, "05_form_evidence_generation")


# ---------------------------------------------------
# Figure 6 — Process memory measurements
# ---------------------------------------------------

memory = benchmark["memory_mib"]

labels = [
    "Initial",
    "After warm-up",
    "Sampled mean",
    "Sampled maximum",
    "Final"
]

values = [
    memory[key]
    for key in [
        "initial_rss",
        "after_warmup",
        "mean_sampled_rss",
        "max_sampled_rss",
        "final_rss"
    ]
]

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    labels,
    values,
    color=[BLUE, BLUE, BLUE, ORANGE, BLUE]
)

ax.bar_label(
    bars,
    labels=[f"{v:.2f}" for v in values],
    padding=4
)

ax.set_ylabel("Process RSS (MiB)")

ax.set_ylim(0, max(values) * 1.25)

ax.set_title(
    f"Form Agent — Memory Usage ({architecture})"
)

ax.grid(axis="y", alpha=0.15)

save(fig, "06_form_memory")


print("\n" + "=" * 60)

print("FORM AGENT VISUALIZATION COMPLETED")

print("=" * 60)

print("Architecture:", architecture)

print("Robustness tests:", robustness["passed"])

print("Integration cases:", integration["passed"])

print("Benchmark executions:", sample_count)

print("Evidence generated:", integration["total_evidences"])

print(
    "Throughput:",
    round(benchmark["throughput_claims_per_second"], 2),
    "claims/sec"
)

print("Figures:", OUTPUT)
