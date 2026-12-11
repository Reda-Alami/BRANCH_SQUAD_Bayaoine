"""Controlled automatic decision and payment tests."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))

from src.integration.decision_engine import BlindArbiter


def create_store(
    amount,
    deductible,
    triggered=None,
    unknown=None,
    score=0.0
):

    triggered = triggered or []
    unknown = unknown or []

    clauses = ["C-01", "C-05"]

    evidences = [
        {
            "evidence_id": f"ev-contract-{cid.lower()}",
            "source_type": "contract",
            "source_ref": (
                "data/synthetic-dataset/contracts/"
                f"auto-policy-synthetic.md#{cid}"
            ),
            "claim": f"Controlled contract reference {cid}",
            "confidence": 1.0,
            "attributes": {
                "clause_id": cid,
                "is_mock": True,
                "is_synthetic": True
            }
        }
        for cid in [
            "C-01", "C-02", "C-03",
            "C-04", "C-05"
        ]
    ]

    return {
        "claim_id": "CLM-EVAL-ARBITER",
        "domain": "auto",
        "evidences": evidences,

        "fraud": {
            "score": score,
            "signals": triggered
        },

        "contract_reasoning": {
            "coverage_candidate": "covered",
            "clause_ids": clauses,
            "evidence_ids": [],
            "eligible_amount_eur": amount,
            "deductible_eur": deductible,
            "proposed_payment_eur": max(
                0.0, amount - deductible
            ),
            "reasons": [
                "Controlled eligible collision scenario."
            ]
        },

        "audit": {
            "status": (
                "inconsistent"
                if triggered
                else "consistent"
            ),
            "issues": [],
            "material_contradictions": bool(triggered),
            "triggered_rules": triggered,
            "unknown_rules": unknown,
            "assessment_coverage": (
                4 - len(unknown)
            ) / 4,
            "evidence_ids": []
        }
    }


@pytest.mark.parametrize(
    "amount,deductible,expected_payment",
    [
        (1850.0, 300.0, 1550.0),
        (4200.0, 500.0, 3700.0),
        (3500.0, 750.0, 2750.0),
        (300.0, 300.0, 0.0),
        (200.0, 500.0, 0.0)
    ],
    ids=[
        "premium_1",
        "premium_2",
        "standard",
        "equal_to_deductible",
        "below_deductible"
    ]
)
def test_automatic_acceptance(
    amount, deductible, expected_payment
):

    store = create_store(amount, deductible)

    decision = BlindArbiter().decide(store)

    assert decision["coverage_decision"] == "covered"

    assert decision["route"] == "automatic"

    assert decision["fraud_risk"] == "low"

    assert decision["approved_payment_eur"] == (
        expected_payment
    )

    assert decision["review_required"] is False

    assert {"C-01", "C-05"}.issubset(
        decision["clause_ids"]
    )

    print(
        f"Amount: {amount} | "
        f"Deductible: {deductible} | "
        f"Payment: {expected_payment}"
    )


@pytest.mark.parametrize(
    "rule,score,amount,deductible",
    [
        ("R01", 0.30, 1850.0, 300.0),
        ("R02", 0.25, 4200.0, 500.0),
        ("R03", 0.25, 3500.0, 750.0),
        ("R04", 0.20, 2500.0, 300.0)
    ]
)
def test_payment_blocked_by_contradiction(
    rule, score, amount, deductible
):

    store = create_store(
        amount,
        deductible,
        triggered=[rule],
        score=score
    )

    decision = BlindArbiter().decide(store)

    assert decision["coverage_decision"] == (
        "undetermined"
    )

    assert decision["route"] == "fraud_review"

    assert decision["fraud_risk"] == "elevated"

    assert decision["approved_payment_eur"] is None

    assert decision["review_required"] is True

    assert "C-04" in decision["clause_ids"]

    print(rule, "| Payment blocked")


def test_payment_blocked_by_uncertainty():

    store = create_store(
        1850.0,
        300.0,
        unknown=["R03"]
    )

    decision = BlindArbiter().decide(store)

    assert decision["coverage_decision"] == (
        "undetermined"
    )

    assert decision["route"] == "human_review"

    assert decision["fraud_risk"] == "unknown"

    assert decision["approved_payment_eur"] is None

    assert decision["review_required"] is True

    assert "C-03" in decision["clause_ids"]

    print("R03 unknown | Human review required")
