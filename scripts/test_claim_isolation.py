import json

from pathlib import Path
from urllib.request import urlopen
from collections import Counter

from src.graph.neo4j_client import Neo4jClient


BASE_URL = "http://127.0.0.1:8000"

ROOT = Path(__file__).resolve().parents[1]

RESULTS = ROOT / "results/integration/final"


def request(path):
    with urlopen(
        BASE_URL + path,
        timeout=120
    ) as response:
        return json.load(response)


print("=" * 65)
print("VERICLAIM - CLAIM ISOLATION AND INTEGRITY")
print("=" * 65)

claims = request("/api/claims")

if isinstance(claims, dict):
    claims = claims["claims"]

claim_ids = [c["claim_id"] for c in claims]

assert len(claim_ids) == len(set(claim_ids)), \
    "Duplicate claims in API"

assert claim_ids, "No claims available"

passed = 0
pending = 0
routes = Counter()

with Neo4jClient() as client:

    assert client.database == "vericlaim-integration"

    for claim_id in claim_ids:

        path = RESULTS / f"{claim_id}.json"

        if not path.is_file():
            print("\n[SKIP] Pending claim:", claim_id)
            pending += 1
            continue

        result = json.loads(path.read_text())

        decision = result["decision"]

        store = result["evidence_store"]

        assert result["claim_id"] == claim_id

        assert store["claim_id"] == claim_id

        assert decision["claim_id"] == claim_id

        evidence_ids = [
            e["evidence_id"]
            for e in store["evidences"]
        ]

        assert len(evidence_ids) == len(set(evidence_ids)), \
            f"Duplicate evidence in {claim_id}"

        assert set(decision["evidence_ids"]).issubset(
            set(evidence_ids)
        ), f"Invalid citations in {claim_id}"

        for evidence in store["evidences"]:

            required_fields = {
                "evidence_id",
                "source_type",
                "source_ref",
                "claim",
                "confidence",
                "attributes"
            }

            assert required_fields.issubset(evidence), (
                f"Invalid evidence structure: {claim_id}"
            )

            assert isinstance(evidence["claim"], str)

            assert evidence["claim"].strip()

            assert isinstance(evidence["attributes"], dict)

            assert 0 <= evidence["confidence"] <= 1

            assert evidence["source_ref"], (
                f"Missing evidence provenance: {claim_id}"
            )

            owner = evidence["attributes"].get("claim_id")

            if owner is not None:
                assert owner == claim_id, (
                    f"Cross-claim evidence: {claim_id}"
                )

        params = {"claim_id": claim_id}

        rows = client.query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:HAS_DECISION]->(d:Decision)
            RETURN d.coverage_decision AS decision,
                   d.route AS route,
                   d.fraud_score AS score,
                   d.clause_ids AS clause_ids
        """, params)

        assert len(rows) == 1, \
            f"Invalid decision count for {claim_id}"

        row = rows[0]

        assert row["decision"] == decision["coverage_decision"]

        assert row["route"] == decision["route"]

        assert abs(
            float(row["score"]) -
            float(decision["fraud_score"])
        ) < 1e-9

        assert set(row["clause_ids"]) == set(
            decision["clause_ids"]
        )

        rows = client.query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:SUPPORTED_BY]->(e:Evidence)
            RETURN e.evidence_id AS evidence_id,
                   e.claim_id AS owner
        """, params)

        assert all(
            r["owner"] == claim_id for r in rows
        ), f"Cross-claim graph evidence: {claim_id}"

        graph_evidence_ids = [
            r["evidence_id"] for r in rows
        ]

        assert len(graph_evidence_ids) == len(
            set(graph_evidence_ids)
        )

        assert set(graph_evidence_ids) == set(evidence_ids), \
            f"Graph and EvidenceStore mismatch: {claim_id}"

        rows = client.query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:HAS_DECISION]->(d:Decision)
                  -[:JUSTIFIED_BY]->(e:Evidence)
            RETURN e.evidence_id AS evidence_id,
                   e.claim_id AS owner
        """, params)

        assert all(
            r["owner"] == claim_id for r in rows
        )

        assert set(
            r["evidence_id"] for r in rows
        ) == set(decision["evidence_ids"]), \
            f"Decision citation mismatch: {claim_id}"

        rows = client.query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:HAS_DECISION]->(d:Decision)
                  -[:HAS_SIGNAL]->(s:FraudSignal)
            RETURN s.rule_id AS rule_id,
                   s.claim_id AS owner
        """, params)

        assert all(
            r["owner"] == claim_id for r in rows
        )

        assert set(
            r["rule_id"] for r in rows
        ) == set(
            result["fraud_assessment"]["triggered_rules"]
        )

        if decision["route"] in {
            "human_review", "fraud_review"
        }:
            assert decision["approved_payment_eur"] is None, \
                f"Unsafe payment in {claim_id}"

        if claim_id.startswith("CLM-NEW-"):

            assert result["execution_mode"] == \
                "user_created_demo"

            claim_path = (
                ROOT / "data/claims" /
                claim_id / "claim.json"
            )

            assert claim_path.is_file()

            saved_claim = json.loads(
                claim_path.read_text()
            )

            assert saved_claim["claim_id"] == claim_id

        routes[decision["route"]] += 1

        print("\n[PASS]", claim_id)
        print("Evidence count:", len(evidence_ids))
        print("Decision:", decision["coverage_decision"])
        print("Route:", decision["route"])
        print("Isolation: OK")
        print("Persistence: OK")
        print("Citation integrity: OK")
        print("Payment safety: OK")

        passed += 1

    rows = client.query("""
        MATCH (c:Claim)-[:SUPPORTED_BY]->(e:Evidence)
        WHERE e.claim_id IS NULL
           OR e.claim_id <> c.claim_id
        RETURN c.claim_id AS claim_id,
               e.evidence_id AS evidence_id
    """)

    assert not rows, f"Cross-claim relationships: {rows}"


assert passed > 0, "No analyzed claims tested"

dashboard = request("/api/dashboard")

assert dashboard["total_claims"] == len(claim_ids)

assert dashboard["analyzed_claims"] == passed

assert dashboard["pending_claims"] == pending

print("\n" + "=" * 65)
print("FINAL RESULTS")
print("=" * 65)

print("Total claims:", len(claim_ids))
print("Validated claims:", passed)
print("Pending claims:", pending)
print("Routes:", dict(routes))

print("\n[PASS] Claim isolation")
print("[PASS] Evidence integrity")
print("[PASS] Decision persistence")
print("[PASS] Citation consistency")
print("[PASS] Fraud signal consistency")
print("[PASS] Dynamic claim persistence")
print("[PASS] Payment safety")
print("[PASS] Dashboard consistency")

print("=" * 65)
