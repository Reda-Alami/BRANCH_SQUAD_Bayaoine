import json
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch

from src.integration.decision_engine import BlindArbiter

ROOT = Path.cwd()
RESULTS = ROOT / "results/integration/final"

arbiter = BlindArbiter()

cases = []

for path in sorted(RESULTS.glob("CLM-*.json")):
    cases.append(json.loads(path.read_text()))

assert len(cases) == 4, "Expected four evaluated claims"

passed = 0


def forbidden(*args, **kwargs):
    raise AssertionError("Forbidden external access")


print("=" * 65)
print("VERICLAIM - BLIND ARBITER VALIDATION")
print("=" * 65)

# Test 1: decisions without external access.

with patch("builtins.open", side_effect=forbidden), \
     patch("io.open", side_effect=forbidden), \
     patch("socket.socket", side_effect=forbidden), \
     patch("neo4j.GraphDatabase.driver", side_effect=forbidden):

    for case in cases:

        store = deepcopy(case["evidence_store"])

        decision = arbiter.decide(store)

        assert decision["claim_id"] == store["claim_id"]

        assert decision["route"] == case["decision"]["route"]

        assert (
            decision["coverage_decision"]
            == case["decision"]["coverage_decision"]
        )

        print("[PASS] Isolated decision:", store["claim_id"])

        passed += 1


# Test 2: invalid evidence citation.

store = deepcopy(cases[0]["evidence_store"])

store["contract_reasoning"]["evidence_ids"].append(
    "ev-nonexistent"
)

try:
    arbiter.decide(store)
except ValueError as error:
    assert str(error) == "citation_invalid"
    print("[PASS] Invalid evidence rejected")
    passed += 1
else:
    raise AssertionError("Invalid evidence accepted")


# Test 3: invalid contract citation.

store = deepcopy(cases[0]["evidence_store"])

store["contract_reasoning"]["clause_ids"].append("C-99")

try:
    arbiter.decide(store)
except ValueError as error:
    assert str(error) == "citation_invalid"
    print("[PASS] Invalid clause rejected")
    passed += 1
else:
    raise AssertionError("Invalid clause accepted")


# Test 4: unresolved uncertainty prevents payment.

store = deepcopy(cases[0]["evidence_store"])

store["audit"]["status"] = "ambiguous"

decision = arbiter.decide(store)

assert decision["route"] == "human_review"
assert decision["approved_payment_eur"] is None

print("[PASS] Uncertain claim cannot be paid automatically")

passed += 1


# Test 5: material contradictions trigger review.

store = deepcopy(cases[0]["evidence_store"])

store["audit"]["material_contradictions"] = True

decision = arbiter.decide(store)

assert decision["route"] == "fraud_review"
assert decision["approved_payment_eur"] is None

print("[PASS] Contradictions trigger fraud review")

passed += 1


print("=" * 65)
print(f"TOTAL: {passed}/8 TESTS PASSED")
print("=" * 65)
