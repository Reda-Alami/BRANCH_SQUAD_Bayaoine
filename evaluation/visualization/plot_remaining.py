import json
import csv
from pathlib import Path
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "results"
OUT = R / "figures"

plt.rcParams.update({
    "font.size": 11,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42
})

BLUE, GREEN, ORANGE = "#2563EB", "#059669", "#D97706"

def load(path):
    return json.loads((R / path).read_text())

def save(fig, folder, name):
    dest = OUT / folder
    dest.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    for ext in ["png", "pdf"]:
        fig.savefig(dest / f"{name}.{ext}", dpi=300,
                    bbox_inches="tight")
    plt.close(fig)
    print("Generated:", name)

def plot(folder, name, title, labels, series, ylabel, fmt=".0f"):
    fig, ax = plt.subplots(figsize=(10, 5.5))
    x = np.arange(len(labels))
    w = 0.75 / len(series)
    for i, (label, values, color) in enumerate(series):
        bars = ax.bar(x + (i-(len(series)-1)/2)*w,
                      values, w, label=label, color=color)
        ax.bar_label(bars, labels=[format(v, fmt) for v in values],
                     padding=4, fontsize=9)
    ax.set_xticks(x, labels)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_ylim(0, max(max(s[1]) for s in series)*1.25)
    ax.grid(axis="y", alpha=.15)
    if len(series) > 1:
        ax.legend(frameon=False)
    save(fig, folder, name)

# VISION DATASET

v = load("vision/eda/dataset_metadata.json")

plot("vision", "01_dataset_cleaning",
     "VehiDE — Dataset Before and After Cleaning",
     ["Images", "Instances"],
     [("Original", [v["original_images"], v["original_instances"]], BLUE),
      ("Final", [v["final_images"], v["final_instances"]], GREEN)],
     "Count")

with (R / "vision/eda/final_class_distribution.csv").open() as f:
    rows = list(csv.DictReader(f))

plot("vision", "02_damage_distribution",
     "VehiDE — Final Damage Class Distribution",
     [r[""].replace("_", "\n") for r in rows],
     [("Instances", [int(r["Final"]) for r in rows], BLUE)],
     "Annotated instances")

splits = ["train", "val", "test"]

plot("vision", "03_dataset_splits",
     "VehiDE — Dataset Partitioning",
     ["Training", "Validation", "Test"],
     [("Images", [v["splits"][s]["images"] for s in splits], BLUE),
      ("Instances", [v["splits"][s]["instances"] for s in splits], GREEN)],
     "Count")

# EVIDENCE PIPELINE

p = load("evaluation/pipeline/summary.json")

plot("pipeline", "01_evidence_distribution",
     "Evidence Pipeline — Evidence Distribution",
     ["Form", "PDF"],
     [("Evidence", list(p["evidence_distribution"][k]
                       for k in ["form", "pdf"]), BLUE)],
     "Structured evidence items")

keys = ["min", "median", "mean", "p95", "p99", "max"]

plot("pipeline", "02_pipeline_latency",
     "Evidence Pipeline — CPU Latency",
     [k.upper() for k in keys],
     [("Latency", [p["latency"][k] for k in keys], BLUE)],
     "Latency (ms)", ".2f")

keys = list(p["evidence_readiness"])

plot("pipeline", "03_evidence_readiness",
     "Evidence Pipeline — Evidence Availability",
     ["R01", "R02", "R03\nDeclaration",
      "R03\nDamage", "R04\nCandidates"],
     [("Claims", [p["evidence_readiness"][k] for k in keys], GREEN)],
     "Claims with available evidence (out of 60)")

# CONTRACT REASONER

c = load("evaluation/contract_benchmark.json")["summary"]

plot("contract", "01_coverage_candidates",
     "Contract Reasoner — Coverage Candidates",
     ["Covered", "Not covered", "Undetermined"],
     [("Claims", [c["coverage_candidate_distribution"][k]
                 for k in ["covered", "not_covered", "undetermined"]], BLUE)],
     "Claims")

a = load("evaluation/contract_audit.json")["summary"]

plot("contract", "02_contract_audit",
     "Contract Reasoner — Source Audit",
     [k.replace("_", "\n") for k in a["checks"]],
     [("Passed", list(a["checks"].values()), GREEN)],
     "Validated checks")

# CONTROLLED R03 — PRELIMINARY

r = load("evaluation/visual_predictions.json")["predictions"]

statuses = ["triggered", "not_triggered", "unknown"]

series = []
for mode, label, color in [
    (True, "Mock allowed", BLUE),
    (False, "Mock rejected", ORANGE)
]:
    counts = Counter(x["status"] for x in r
                     if x["allow_mock"] is mode)
    series.append((label, [counts[s] for s in statuses], color))

plot("visual_rule", "01_r03_preliminary",
     "R03 — Preliminary Controlled Visual Scenarios",
     ["Triggered", "Not triggered", "Unknown"],
     series, "Scenarios")

print("\nVISUALIZATION COMPLETED")
