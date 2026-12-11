"""Independently audit contract results against source documents."""

import json
import re

from pathlib import Path
from decimal import Decimal
from collections import Counter
from datetime import date

import fitz


ROOT = Path(__file__).resolve().parents[2]

MANIFEST = ROOT / "evaluation/datasets/manifest.json"

BENCHMARK = (
    ROOT / "results/evaluation/contract_benchmark.json"
)

POLICIES = (
    ROOT / "data/synthetic-dataset/policies.json"
)

OUTPUT = (
    ROOT / "results/evaluation/contract_audit.json"
)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():

    if OUTPUT.exists():
        raise FileExistsError("Contract audit already exists.")

    manifest = load_json(MANIFEST)
    benchmark = load_json(BENCHMARK)

    policies = {
        item["policy_id"]: item
        for item in load_json(POLICIES)
    }

    predictions = {
        item["claim_id"]: item["contract_reasoning"]
        for item in benchmark["records"]
    }

    assert len(predictions) == 60

    checks = Counter()
    failures = []
    records = []

    for entry in manifest["claims"]:

        claim_id = entry["claim_id"]

        source = ROOT / entry["source_ref"]
        claim = load_json(source)

        policy = policies[claim["policy_id"]]

        actual = predictions[claim_id]

        incident = claim["incident"]
        incident_date = date.fromisoformat(
            incident["date"]
        )

        active = (
            date.fromisoformat(policy["effective_from"])
            <= incident_date
            <= date.fromisoformat(policy["effective_to"])
        )

        estimate_path = source.parent / "estimate.pdf"

        estimate_amount = None

        if estimate_path.is_file():

            with fitz.open(estimate_path) as pdf:
                text = pdf[0].get_text()

            currency_present = bool(
                re.search(
                    r"(?m)^Currency:\s*EUR\s*$",
                    text
                )
            )

            amount_match = re.search(
                r"Total Amount:\s*(\d+(?:\.\d+)?)\s*EUR",
                text
            )

            if currency_present and amount_match:

                estimate_amount = Decimal(
                    amount_match.group(1)
                )

        expected_payment = None
        expected_deductible = None
        expected_amount = None

        if incident["type"] == "mechanical_failure":

            expected_candidate = "not_covered"
            required_clauses = {"C-02"}

        elif incident["type"] == "collision":

            if (
                not active
                or "collision_damage" not in policy["coverage"]
            ):

                expected_candidate = "not_covered"
                required_clauses = {"C-01"}

            elif (
                estimate_amount is None
                or not incident.get("description")
            ):

                expected_candidate = "undetermined"
                required_clauses = {"C-01", "C-03"}

            else:

                expected_candidate = "covered"

                required_clauses = {"C-01", "C-05"}

                expected_amount = estimate_amount

                expected_deductible = Decimal(
                    str(policy["deductible_eur"])
                )

                expected_payment = max(
                    Decimal("0"),
                    expected_amount - expected_deductible
                )

        else:

            expected_candidate = "undetermined"
            required_clauses = {"C-03"}

        def equal_amount(value, reference):

            if reference is None:
                return value is None

            return (
                value is not None
                and Decimal(str(value)) == reference
            )

        case_checks = {
            "coverage_candidate": (
                actual["coverage_candidate"]
                == expected_candidate
            ),

            "eligible_amount": equal_amount(
                actual["eligible_amount_eur"],
                expected_amount
            ),

            "policy_deductible": equal_amount(
                actual["deductible_eur"],
                expected_deductible
            ),

            "proposed_payment": equal_amount(
                actual["proposed_payment_eur"],
                expected_payment
            ),

            "required_clauses": (
                required_clauses.issubset(
                    actual["clause_ids"]
                )
            )
        }

        for name, passed in case_checks.items():

            checks[name] += int(passed)

            if not passed:

                failures.append({
                    "claim_id": claim_id,
                    "failed_check": name,
                    "actual": actual
                })

        records.append({
            "claim_id": claim_id,
            "expected_candidate": expected_candidate,
            "expected_amount_eur": (
                float(expected_amount)
                if expected_amount is not None
                else None
            ),
            "expected_deductible_eur": (
                float(expected_deductible)
                if expected_deductible is not None
                else None
            ),
            "expected_payment_eur": (
                float(expected_payment)
                if expected_payment is not None
                else None
            ),
            "checks": case_checks
        })

    fully_valid = sum(
        all(item["checks"].values())
        for item in records
    )

    total_checks = len(records) * 5

    summary = {
        "experiment": "independent_contract_source_audit",
        "total_claims": len(records),
        "fully_valid_claims": fully_valid,
        "total_checks": total_checks,
        "passed_checks": sum(checks.values()),
        "failed_checks": len(failures),
        "checks": dict(checks),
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

    print("=" * 65)
    print("INDEPENDENT CONTRACT SOURCE AUDIT")
    print("=" * 65)

    print(json.dumps(summary, indent=2))

    print("\nSaved:", OUTPUT)

    if failures:
        raise SystemExit(1)

    print("\nCONTRACT SOURCE AUDIT: PASSED")


if __name__ == "__main__":
    main()
