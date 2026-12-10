"""Performance benchmark for the VeriClaim Form Agent."""

import json
import sys
import os
import platform
import statistics
import math

from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter

import psutil


PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from agents.form_agent import FormAgent


OUTPUT_DIR = PROJECT_ROOT / "results/form"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

REPETITIONS = 200

WARMUP_ITERATIONS = 10


def percentile(values, p):

    ordered = sorted(values)

    position = (len(ordered) - 1) * p / 100

    lower = math.floor(position)

    upper = math.ceil(position)

    if lower == upper:
        return ordered[lower]

    fraction = position - lower

    return (
        ordered[lower] * (1 - fraction)
        + ordered[upper] * fraction
    )


def summarize(values):

    return {
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "std": statistics.pstdev(values),
        "min": min(values),
        "max": max(values),
        "p95": percentile(values, 95),
        "p99": percentile(values, 99)
    }


def main():

    agent = FormAgent()

    process = psutil.Process(os.getpid())

    def memory_mb():

        return process.memory_info().rss / 1024**2

    sample = json.loads(
        (
            PROJECT_ROOT
            / "data/sample-claim/claim.json"
        ).read_text()
    )

    synthetic_claims = json.loads(
        (
            PROJECT_ROOT
            / "data/synthetic-dataset/claims.json"
        ).read_text()
    )

    cases = [
        (
            sample,
            "data/sample-claim/claim.json",
            "needs_human_review"
        )
    ]

    cases.extend([
        (
            claim,
            f"data/synthetic-dataset/claims.json#/{index}",
            "success"
        )
        for index, claim in enumerate(synthetic_claims)
    ])

    # --------------------------------------------
    # WARM-UP
    # --------------------------------------------

    initial_ram = memory_mb()

    for index in range(WARMUP_ITERATIONS):

        claim, source, expected = cases[
            index % len(cases)
        ]

        result = agent.process(
            claim_data=claim,
            source_ref=source,
            is_synthetic=True
        )

        assert result["status"] == expected
        assert not result["errors"]

    warmup_ram = memory_mb()

    # --------------------------------------------
    # BENCHMARK
    # --------------------------------------------

    latencies = []

    memory_samples = []

    status_counts = Counter()

    per_claim_latencies = defaultdict(list)

    total_evidences = 0

    errors = 0

    benchmark_start = perf_counter()

    print("=" * 65)
    print("FORM AGENT PERFORMANCE BENCHMARK")
    print("=" * 65)

    for iteration in range(REPETITIONS):

        for claim, source, expected in cases:

            start = perf_counter()

            result = agent.process(
                claim_data=claim,
                source_ref=source,
                is_synthetic=True
            )

            elapsed_ms = (
                perf_counter() - start
            ) * 1000

            latencies.append(elapsed_ms)

            memory_samples.append(memory_mb())

            per_claim_latencies[
                claim["claim_id"]
            ].append(elapsed_ms)

            status_counts[result["status"]] += 1

            total_evidences += len(
                result["evidences"]
            )

            if (
                result["errors"]
                or result["status"] != expected
            ):

                errors += 1

        if (iteration + 1) % 50 == 0:

            print(
                f"Processed: "
                f"{len(latencies)}/"
                f"{REPETITIONS * len(cases)}"
            )

    duration = perf_counter() - benchmark_start

    # --------------------------------------------
    # RESULTS
    # --------------------------------------------

    metrics = {
        "agent": "form_agent",

        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "architecture": platform.machine(),
            "logical_cores": os.cpu_count(),
            "device": "cpu"
        },

        "configuration": {
            "distinct_claims": len(cases),
            "repetitions_per_claim": REPETITIONS,
            "warmup_iterations": WARMUP_ITERATIONS
        },

        "processed_claims": len(latencies),

        "errors": errors,

        "status_distribution": dict(status_counts),

        "total_evidences": total_evidences,

        "latency_ms": summarize(latencies),

        "throughput_claims_per_second": (
            len(latencies) / duration
        ),

        "memory_mib": {
            "initial_rss": initial_ram,
            "after_warmup": warmup_ram,
            "mean_sampled_rss": statistics.mean(
                memory_samples
            ),
            "max_sampled_rss": max(memory_samples),
            "final_rss": memory_mb()
        },

        "per_claim_latency_ms": {
            claim_id: summarize(values)
            for claim_id, values
            in per_claim_latencies.items()
        },

        "total_duration_seconds": duration
    }

    output_path = (
        OUTPUT_DIR
        / "form_benchmark_metrics.json"
    )

    output_path.write_text(
        json.dumps(
            metrics,
            indent=4,
            allow_nan=False
        ),
        encoding="utf-8"
    )

    print("\n" + json.dumps(metrics, indent=4))

    print("\nResults:", output_path)

    assert errors == 0

    print("\nBENCHMARK COMPLETED SUCCESSFULLY")


if __name__ == "__main__":

    main()
