"""Robustness tests for the VeriClaim Form Agent."""

import json
import sys

from pathlib import Path
from copy import deepcopy

from jsonschema import Draft202012Validator


PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from agents.form_agent import FormAgent


OUTPUT_DIR = PROJECT_ROOT / "results/form"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def main():

    agent = FormAgent()

    schema = json.loads(
        (
            PROJECT_ROOT
            / "contracts/evidence-store.schema.json"
        ).read_text()
    )

    evidence_validator = Draft202012Validator(
        schema["properties"]["evidences"]["items"]
    )

    claims = json.loads(
        (
            PROJECT_ROOT
            / "data/synthetic-dataset/claims.json"
        ).read_text()
    )

    base = claims[0]

    cases = []

    def add_case(
        name,
        category,
        mutation,
        forbidden_evidence=None,
        zero_evidence=False,
        expected_consistency=None
    ):

        claim = deepcopy(base)

        mutation(claim)

        cases.append({
            "name": name,
            "category": category,
            "input": claim,
            "forbidden_evidence": forbidden_evidence,
            "zero_evidence": zero_evidence,
            "expected_consistency": expected_consistency
        })

    # --------------------------------------------
    # 1. INPUT STRUCTURE
    # --------------------------------------------

    for name, value in [
        ("Null input", None),
        ("List input", []),
        ("String input", "invalid claim")
    ]:

        cases.append({
            "name": name,
            "category": "input_structure",
            "input": value,
            "forbidden_evidence": None,
            "zero_evidence": True,
            "expected_consistency": "ambiguous"
        })

    # --------------------------------------------
    # 2. IDENTITY AND DOMAIN
    # --------------------------------------------

    add_case(
        "Missing claim ID",
        "identity",
        lambda c: c.pop("claim_id"),
        zero_evidence=True
    )

    add_case(
        "Invalid claim ID",
        "identity",
        lambda c: c.update(claim_id="INVALID"),
        zero_evidence=True
    )

    add_case(
        "Missing policy ID",
        "identity",
        lambda c: c.pop("policy_id"),
        zero_evidence=True
    )

    add_case(
        "Invalid policy ID",
        "identity",
        lambda c: c.update(policy_id="INVALID"),
        zero_evidence=True
    )

    add_case(
        "Unsupported domain",
        "identity",
        lambda c: c.update(domain="health"),
        zero_evidence=True
    )

    # --------------------------------------------
    # 3. DATE VALIDATION
    # --------------------------------------------

    add_case(
        "Impossible incident date",
        "dates",
        lambda c: c["incident"].update(
            date="2026-02-30"
        ),
        forbidden_evidence="ev-form-incident-date"
    )

    add_case(
        "Invalid date format",
        "dates",
        lambda c: c["incident"].update(
            date="17/11/2026"
        ),
        forbidden_evidence="ev-form-incident-date"
    )

    add_case(
        "Missing incident date",
        "dates",
        lambda c: c["incident"].pop("date"),
        forbidden_evidence="ev-form-incident-date"
    )

    add_case(
        "Incident after declaration",
        "dates",
        lambda c: c.update(
            declared_at="2026-11-16T09:00:00Z"
        ),
        expected_consistency="inconsistent"
    )

    # --------------------------------------------
    # 4. FINANCIAL VALIDATION
    # --------------------------------------------

    for name, amount in [
        ("Negative amount", -100),
        ("Boolean amount", True),
        ("Text amount", "1850 EUR"),
        ("Infinite amount", float("inf")),
        ("NaN amount", float("nan"))
    ]:

        add_case(
            name,
            "financial",
            lambda c, v=amount: c.update(
                estimated_amount_eur=v
            ),
            forbidden_evidence="ev-form-declared-amount"
        )

    # --------------------------------------------
    # 5. BUSINESS FIELDS
    # --------------------------------------------

    add_case(
        "Unsupported incident type",
        "business",
        lambda c: c["incident"].update(
            type="unknown_event"
        ),
        forbidden_evidence="ev-form-incident-type"
    )

    add_case(
        "Missing incident type",
        "business",
        lambda c: c["incident"].pop("type"),
        forbidden_evidence="ev-form-incident-type"
    )

    add_case(
        "Empty incident description",
        "business",
        lambda c: c["incident"].update(
            description="   "
        ),
        forbidden_evidence="ev-form-incident-description"
    )

    # --------------------------------------------
    # 6. ATTACHMENTS
    # --------------------------------------------

    add_case(
        "Invalid attachment structure",
        "attachments",
        lambda c: c.update(
            attachments="image.jpg"
        )
    )

    add_case(
        "Unsupported attachment extension",
        "attachments",
        lambda c: c.update(
            attachments=["program.exe"]
        )
    )

    add_case(
        "Attachment type mismatch",
        "attachments",
        lambda c: c.update(
            attachments=[
                {
                    "type": "image",
                    "path": "document.pdf"
                }
            ]
        )
    )

    # --------------------------------------------
    # 7. CONFLICTING FIELDS
    # --------------------------------------------

    add_case(
        "Conflicting policy identifiers",
        "contradictions",
        lambda c: c.update(
            policy={"policy_id": "POL-OTHER-001"}
        ),
        zero_evidence=True,
        expected_consistency="inconsistent"
    )

    add_case(
        "Conflicting declared amounts",
        "contradictions",
        lambda c: c["incident"].update(
            estimated_amount_eur=9999
        ),
        forbidden_evidence="ev-form-declared-amount",
        expected_consistency="inconsistent"
    )

    assert len(cases) == 25

    # --------------------------------------------
    # EXECUTE TESTS
    # --------------------------------------------

    results = []

    print("=" * 70)
    print("FORM AGENT ROBUSTNESS TESTS")
    print("=" * 70)

    for index, case in enumerate(cases, start=1):

        result = agent.process(
            claim_data=case["input"],
            source_ref=f"robustness-case-{index}.json",
            is_synthetic=True
        )

        evidences = result["evidences"]

        evidence_ids = {
            e["evidence_id"]
            for e in evidences
        }

        failures = []

        if result["status"] != "needs_human_review":

            failures.append(
                "Invalid input accepted automatically"
            )

        if case["zero_evidence"] and evidences:

            failures.append(
                "Evidence generated for invalid identity"
            )

        forbidden = case["forbidden_evidence"]

        if forbidden and forbidden in evidence_ids:

            failures.append(
                f"Invalid evidence generated: {forbidden}"
            )

        expected = case["expected_consistency"]

        if (
            expected is not None
            and result["consistency"]["status"] != expected
        ):

            failures.append(
                "Unexpected consistency status"
            )

        if len(evidence_ids) != len(evidences):

            failures.append("Duplicate evidence IDs")

        for evidence in evidences:

            if not evidence_validator.is_valid(evidence):

                failures.append("Invalid evidence schema")

        try:

            json.dumps(result, allow_nan=False)

        except (TypeError, ValueError):

            failures.append("Non JSON-compatible output")

        passed = not failures

        record = {
            "test_id": index,
            "name": case["name"],
            "category": case["category"],
            "passed": passed,
            "agent_status": result["status"],
            "consistency": result["consistency"],
            "identity_valid": result["identity_valid"],
            "evidence_count": len(evidences),
            "evidence_ids": sorted(evidence_ids),
            "validation": result["validation"],
            "errors": result["errors"],
            "failures": failures,
            "processing_time_seconds":
                result["processing_time_seconds"]
        }

        results.append(record)

        status = "PASSED" if passed else "FAILED"

        print(
            f"[{index:02d}/25] "
            f"{case['name']:35s} | "
            f"{status:6s} | "
            f"Evidence: {len(evidences)}"
        )

        if failures:

            for failure in failures:

                print("    Failure:", failure)

    passed_count = sum(
        item["passed"]
        for item in results
    )

    output = {
        "total_tests": len(results),
        "passed": passed_count,
        "failed": len(results) - passed_count,
        "success_rate": passed_count / len(results),
        "results": results
    }

    output_path = (
        OUTPUT_DIR / "form_robustness_results.json"
    )

    output_path.write_text(
        json.dumps(
            output,
            indent=4,
            ensure_ascii=False,
            allow_nan=False
        ),
        encoding="utf-8"
    )

    print("\n" + "=" * 70)

    print(
        f"ROBUSTNESS TESTS: "
        f"{passed_count}/{len(results)} PASSED"
    )

    print("Failed:", len(results) - passed_count)

    print("Results:", output_path)

    print("=" * 70)

    assert passed_count == len(results)


if __name__ == "__main__":

    main()
