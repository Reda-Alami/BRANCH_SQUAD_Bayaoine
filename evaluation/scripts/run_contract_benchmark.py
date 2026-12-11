"""Evaluate contract reasoning independently of Neo4j."""

import json
import sys
import time
import hashlib

from pathlib import Path
from collections import Counter
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))

from src.integration.decision_engine import ContractReasoner
from metrics import latency_metrics


MANIFEST = ROOT / "evaluation/datasets/manifest.json"

STORES = (
    ROOT / "results/evaluation/pipeline/evidence_stores"
)

OUTPUT = (
    ROOT / "results/evaluation/contract_benchmark.json"
)


def load_json(path):

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def main():

    if OUTPUT.exists():

        raise FileExistsError(
            "Contract benchmark already exists."
        )

    manifest = load_json(MANIFEST)

    reasoner = ContractReasoner()

    records = []
    failures = []
    latencies = []

    print("=" * 70)
    print("VERICLAIM CONTRACT REASONER BENCHMARK")
    print("=" * 70)

    for entry in manifest["claims"]:

        claim_id = entry["claim_id"]

        try:

            source = ROOT / entry["source_ref"]

            assert hashlib.sha256(
                source.read_bytes()
            ).hexdigest() == entry["files"]["claim.json"]

            claim = load_json(source)

            saved = load_json(
                STORES / f"{claim_id}.json"
            )

            store = saved["evidence_store"]

            assert claim["claim_id"] == claim_id
            assert store["claim_id"] == claim_id

            start = time.perf_counter_ns()

            result = reasoner.process(claim, store)

            elapsed_ms = (
                time.perf_counter_ns() - start
            ) / 1_000_000

            candidate = result["coverage_candidate"]

            amount = result["eligible_amount_eur"]
            deductible = result["deductible_eur"]
            payment = result["proposed_payment_eur"]

            payment_check = None

            if candidate == "covered":

                assert amount is not None
                assert deductible is not None
                assert payment is not None

                reference_payment = max(
                    Decimal("0"),
                    Decimal(str(amount))
                    - Decimal(str(deductible))
                )

                payment_check = (
                    Decimal(str(payment))
                    == reference_payment
                )

                assert payment_check

            else:

                assert payment is None

            evidence_ids = {
                item["evidence_id"]
                for item in store["evidences"]
            }

            assert set(
                result["evidence_ids"]
            ).issubset(evidence_ids)

            for clause in result["clause_ids"]:

                assert (
                    f"ev-contract-{clause.lower()}"
                    in evidence_ids
                )

            records.append({
                "claim_id": claim_id,
                "coverage_candidate": candidate,
                "payment_formula_valid": payment_check,
                "latency_ms": elapsed_ms,
                "contract_reasoning": result
            })

            latencies.append(elapsed_ms)

            print(
                f"{claim_id} | "
                f"{candidate:<14} | "
                f"Deductible: {str(deductible):<6} | "
                f"Payment: {payment}"
            )

        except Exception as error:

            failures.append({
                "claim_id": claim_id,
                "error": str(error),
                "error_type": type(error).__name__
            })

            print(claim_id, "| FAILED:", error)

    distribution = Counter(
        item["coverage_candidate"]
        for item in records
    )

    payment_cases = [
        item for item in records
        if item["payment_formula_valid"] is not None
    ]

    summary = {
        "experiment": "contract_reasoner",
        "total_claims": len(manifest["claims"]),
        "successful_claims": len(records),
        "failed_claims": len(failures),
        "coverage_candidate_distribution": dict(
            distribution
        ),
        "payment_formula_cases": len(payment_cases),
        "valid_payment_formulas": sum(
            item["payment_formula_valid"]
            for item in payment_cases
        ),
        "latency": (
            latency_metrics(latencies)
            if latencies else None
        ),
        "ground_truth_accessed": False,
        "neo4j_accessed": False
    }

    OUTPUT.write_text(
        json.dumps({
            "summary": summary,
            "records": records,
            "failures": failures
        }, indent=2) + "\n",
        encoding="utf-8"
    )

    print("\nCONTRACT BENCHMARK SUMMARY")

    print(json.dumps(summary, indent=2))

    print("\nSaved:", OUTPUT)

    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
