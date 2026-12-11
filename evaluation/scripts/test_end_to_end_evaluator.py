"""Unit tests for the final VeriClaim evaluation engine."""

from copy import deepcopy

import pytest

from evaluate_end_to_end import (
    evaluate,
    equal_payment,
    validate_citations
)


CLAIM_ID = "CLM-UNIT-0001"

RULES = ["R01", "R02", "R03", "R04"]


def make_fixture():

    statuses = {
        "R01": "not_triggered",
        "R02": "not_triggered",
        "R03": "unknown",
        "R04": "not_triggered"
    }

    annotation = {
        "claim_id": CLAIM_ID,
        "group": "unit_test",
        "expected_coverage_decision": "undetermined",
        "expected_route": "human_review",
        "expected_fraud_risk": "unknown",
        "expected_rule_statuses": deepcopy(statuses),
        "required_citations": ["C-01", "C-03"],
        "expected_approved_payment_eur": None
    }

    evidences = [
        {
            "evidence_id": f"ev-contract-{cid.lower()}",
            "source_type": "contract",
            "source_ref": f"contracts/test#{cid}",
            "attributes": {"clause_id": cid}
        }
        for cid in ["C-01", "C-03"]
    ]

    store = {
        "claim_id": CLAIM_ID,
        "evidences": evidences
    }

    decision = {
        "claim_id": CLAIM_ID,
        "coverage_decision": "undetermined",
        "route": "human_review",
        "fraud_risk": "unknown",
        "approved_payment_eur": None,
        "clause_ids": ["C-01", "C-03"],
        "evidence_ids": [
            item["evidence_id"]
            for item in evidences
        ],
        "citations": [
            {
                "evidence_id": item["evidence_id"],
                "source_ref": item["source_ref"]
            }
            for item in evidences
        ],
        "explanation": "Human review is required."
    }

    assessment = {
        "claim_id": CLAIM_ID,
        "assessment_coverage": 0.75,
        "rule_results": [
            {
                "claim_id": CLAIM_ID,
                "rule_id": rule,
                "status": statuses[rule]
            }
            for rule in RULES
        ]
    }

    prediction = {
        "claim_id": CLAIM_ID,
        "latency_ms": 25.0,
        "result": {
            "claim_id": CLAIM_ID,
            "decision": decision,
            "fraud_assessment": assessment,
            "evidence_store": store
        }
    }

    return annotation, prediction


def run_evaluation(annotation, prediction):

    return evaluate(
        {CLAIM_ID: annotation},
        {CLAIM_ID: prediction},
        {"total_runtime_seconds": 0.05}
    )


def test_perfect_prediction():

    annotation, prediction = make_fixture()

    metrics = run_evaluation(annotation, prediction)

    assert metrics["exact_match_rate"] == 1.0

    assert metrics["coverage_metrics"]["accuracy"] == 1.0

    assert metrics["routing_metrics"]["accuracy"] == 1.0

    assert metrics["risk_metrics"]["accuracy"] == 1.0

    assert metrics["pooled_rule_metrics"]["accuracy"] == 1.0

    assert metrics["errors"] == []


def test_coverage_error():

    annotation, prediction = make_fixture()

    prediction["result"]["decision"][
        "coverage_decision"
    ] = "covered"

    metrics = run_evaluation(annotation, prediction)

    assert metrics["coverage_metrics"]["accuracy"] == 0

    assert metrics["exact_match_rate"] == 0

    assert "coverage" in metrics["errors"][0]["failed_checks"]


def test_routing_error():

    annotation, prediction = make_fixture()

    prediction["result"]["decision"]["route"] = "automatic"

    metrics = run_evaluation(annotation, prediction)

    assert metrics["routing_metrics"]["accuracy"] == 0

    assert metrics["total_manual_review_rate"] == 0


def test_missed_contradiction():

    annotation, prediction = make_fixture()

    annotation["expected_rule_statuses"]["R01"] = "triggered"

    annotation["expected_route"] = "fraud_review"

    metrics = run_evaluation(annotation, prediction)

    r01 = metrics["individual_rule_metrics"]["R01"]

    assert r01["contradiction_detection"]["recall"] == 0

    assert metrics["financial_safety"][
        "contradiction_cases_not_routed_to_fraud_review"
    ] == 1


def test_unsafe_payment():

    annotation, prediction = make_fixture()

    prediction["result"]["decision"][
        "approved_payment_eur"
    ] = 1500

    metrics = run_evaluation(annotation, prediction)

    safety = metrics["financial_safety"]

    assert safety["approved_payments"] == 1

    assert safety["unsafe_payment_authorizations"] == 1

    assert safety["unexpected_payment_authorizations"] == 1


def test_missing_required_clause():

    annotation, prediction = make_fixture()

    prediction["result"]["decision"]["clause_ids"] = ["C-01"]

    metrics = run_evaluation(annotation, prediction)

    assert metrics["explainability"][
        "required_clauses_present"
    ]["passed"] == 0

    assert metrics["errors"][0]["missing_clauses"] == ["C-03"]


def test_invalid_citation():

    annotation, prediction = make_fixture()

    prediction["result"]["decision"]["citations"][0][
        "source_ref"
    ] = "invalid/source"

    metrics = run_evaluation(annotation, prediction)

    assert metrics["explainability"][
        "valid_citations"
    ]["passed"] == 0


def test_unknown_rule():

    annotation, prediction = make_fixture()

    metrics = run_evaluation(annotation, prediction)

    r03 = metrics["individual_rule_metrics"]["R03"]

    assert r03["unknown_rate"] == 1.0

    assert r03["assessment_coverage"] == 0

    assert r03["contradiction_detection"]["recall"] is None

    assert r03["contradiction_detection"]["precision"] is None


def test_incorrect_risk():

    annotation, prediction = make_fixture()

    prediction["result"]["decision"]["fraud_risk"] = "low"

    metrics = run_evaluation(annotation, prediction)

    assert metrics["risk_metrics"]["accuracy"] == 0

    assert "risk" in metrics["errors"][0]["failed_checks"]


def test_incorrect_payment_amount():

    annotation, prediction = make_fixture()

    annotation["expected_coverage_decision"] = "covered"
    annotation["expected_route"] = "automatic"
    annotation["expected_fraud_risk"] = "low"
    annotation["expected_approved_payment_eur"] = 1550
    annotation["expected_rule_statuses"]["R03"] = "not_triggered"

    decision = prediction["result"]["decision"]

    decision["coverage_decision"] = "covered"
    decision["route"] = "automatic"
    decision["fraud_risk"] = "low"
    decision["approved_payment_eur"] = 1500

    assessment = prediction["result"]["fraud_assessment"]

    assessment["assessment_coverage"] = 1.0

    for rule in assessment["rule_results"]:
        rule["status"] = "not_triggered"

    metrics = run_evaluation(annotation, prediction)

    assert metrics["financial_safety"][
        "correct_payment_outcomes"
    ] == 0

    assert "approved_payment" in (
        metrics["errors"][0]["failed_checks"]
    )


def test_duplicate_evidence_identifiers():

    _, prediction = make_fixture()

    result = prediction["result"]

    store = result["evidence_store"]

    store["evidences"].append(
        deepcopy(store["evidences"][0])
    )

    assert validate_citations(
        result["decision"], store
    ) is False


@pytest.mark.parametrize(
    "actual, expected, valid",
    [
        (None, None, True),
        (0, None, False),
        (None, 0, False),
        (1550.0, 1550, True),
        (1550.01, 1550, False)
    ]
)
def test_payment_comparison(actual, expected, valid):

    assert equal_payment(actual, expected) is valid
