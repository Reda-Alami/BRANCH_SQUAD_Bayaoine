import json
from copy import deepcopy
from pathlib import Path

from agents.form_agent import FormAgent
from agents.evidence_builder import EvidenceBuilder

ROOT = Path(__file__).resolve().parents[1]

DATA = ROOT / "data/synthetic-dataset"

agent = FormAgent()
validator = EvidenceBuilder()

claims_path = DATA / "claims.json"

payload = json.loads(
    claims_path.read_text(encoding="utf-8")
)

if isinstance(payload, list):
    claims = payload
    prefix = "#"
elif isinstance(payload, dict) and "claims" in payload:
    claims = payload["claims"]
    prefix = "#/claims"
else:
    raise ValueError("Unsupported claims dataset structure")

mapping = {
    "ev-form-incident-date": "incident_date",
    "ev-form-incident-type": "incident_type",
    "ev-form-declared-amount": "amount_eur"
}

print("=" * 65)
print("VERICLAIM - FORM AGENT / KNOWLEDGE GRAPH COMPATIBILITY")
print("=" * 65)

passed = 0

for index, claim in enumerate(claims):

    original = deepcopy(claim)

    source = (
        "data/synthetic-dataset/claims.json"
        f"{prefix}/{index}"
    )

    result = agent.process(
        claim_data=claim,
        source_ref=source,
        is_synthetic=True
    )

    assert claim == original, "Original claim modified"

    assert result["identity_valid"], result

    assert result["claim_id"] == claim["claim_id"]

    assert not result["errors"], result["errors"]

    assert result["status"] == "success", result

    evidences = {
        e["evidence_id"]: e
        for e in result["evidences"]
    }

    assert len(evidences) == len(result["evidences"])

    for evidence_id, attribute in mapping.items():

        assert evidence_id in evidences, evidence_id

        evidence = evidences[evidence_id]

        assert attribute in evidence["attributes"]

        assert evidence["source_type"] == "form"

        assert evidence["attributes"]["is_synthetic"] is True

        assert evidence["attributes"]["verification_status"] == (
            "self_reported"
        )

        assert evidence["source_ref"].startswith(source + "/")

    assert (
        evidences["ev-form-incident-date"]["attributes"]["incident_date"]
        == claim["incident"]["date"]
    )

    assert (
        evidences["ev-form-incident-type"]["attributes"]["incident_type"]
        == claim["incident"]["type"]
    )

    assert (
        evidences["ev-form-declared-amount"]["attributes"]["amount_eur"]
        == claim["estimated_amount_eur"]
    )

    assert "ev-form-domain" not in evidences

    store = {
        "claim_id": result["claim_id"],
        "domain": result["domain"],
        "evidences": result["evidences"],
        "fraud": {
            "score": 0.0,
            "signals": []
        },
        "consistency": result["consistency"]
    }

    validator.validate_store(store)

    repeated = agent.process(
        claim_data=claim,
        source_ref=source,
        is_synthetic=True
    )

    assert repeated["evidences"] == result["evidences"]

    print(f"\nClaim: {result['claim_id']}")
    print(f"Status: {result['status']}")
    print(f"Evidence count: {len(evidences)}")
    print(f"Domain inferred: {result['domain_inferred']}")
    print("KG identifiers: OK")
    print("Business attributes: OK")
    print("EvidenceStore schema: OK")
    print("Source provenance: OK")
    print("Original input preserved: OK")
    print("Deterministic evidence: OK")

    passed += 1


print("\n" + "=" * 65)
print("NESTED SAMPLE CLAIM")
print("=" * 65)

sample_path = ROOT / "data/sample-claim/claim.json"

sample = json.loads(
    sample_path.read_text(encoding="utf-8")
)

original = deepcopy(sample)

result = agent.process(
    claim_data=sample,
    source_ref="data/sample-claim/claim.json",
    is_synthetic=True
)

assert sample == original

assert result["identity_valid"]

assert not result["errors"]

assert result["status"] == "needs_human_review"

assert "missing_incident_type" in result["consistency"]["issues"]

assert result["normalized_claim"]["policy_id"] == (
    sample["policy"]["policy_id"]
)

assert result["normalized_claim"]["estimated_amount_eur"] == (
    sample["incident"]["estimated_amount_eur"]
)

assert not any(
    e["evidence_id"] == "ev-form-incident-type"
    for e in result["evidences"]
)

validator.validate_store({
    "claim_id": result["claim_id"],
    "domain": result["domain"],
    "evidences": result["evidences"],
    "fraud": {"score": 0.0, "signals": []},
    "consistency": result["consistency"]
})

print(f"Claim: {result['claim_id']}")
print(f"Status: {result['status']}")
print(f"Evidence count: {len(result['evidences'])}")
print(f"Issues: {result['consistency']['issues']}")
print("Nested JSON normalization: OK")
print("Missing incident type handling: OK")
print("EvidenceStore schema: OK")

passed += 1

print("\n" + "=" * 65)
print(f"COMPATIBILITY TESTS PASSED: {passed}/{len(claims) + 1}")
print("=" * 65)
