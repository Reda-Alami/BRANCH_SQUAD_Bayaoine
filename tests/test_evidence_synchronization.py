from uuid import uuid4

from src.graph.graph_builder import build_graph
from src.graph.neo4j_client import Neo4jClient


CLAIM_ID = f"TEST-SYNC-{uuid4().hex}"


def make_evidence(letter):
    return {
        "evidence_id": f"ev-sync-{letter.lower()}",
        "source_type": "form",
        "claim": f"Synthetic test evidence {letter}",
        "confidence": 1.0,
        "attributes": {
            "is_synthetic": True,
            "is_mock": True
        }
    }


def make_store(letters):
    return {
        "claim_id": CLAIM_ID,
        "domain": "auto",
        "evidences": [
            make_evidence(letter)
            for letter in letters
        ],
        "fraud": {
            "score": 0.0,
            "signals": []
        },
        "consistency": {
            "status": "consistent",
            "issues": []
        }
    }


def active_evidences(client):
    result = client.query("""
        MATCH (c:Claim {claim_id: $claim_id})
              -[:SUPPORTED_BY]->(e:Evidence)
        RETURN e.evidence_id AS evidence_id
        ORDER BY evidence_id
    """, {"claim_id": CLAIM_ID})

    return [row["evidence_id"] for row in result]


def historical_evidences(client):
    result = client.query("""
        MATCH (e:Evidence {claim_id: $claim_id})
        RETURN e.evidence_id AS evidence_id
        ORDER BY evidence_id
    """, {"claim_id": CLAIM_ID})

    return [row["evidence_id"] for row in result]


def expected_ids(letters):
    return sorted(
        f"ev-sync-{letter.lower()}"
        for letter in letters
    )


def check_active(client, letters):
    actual = active_evidences(client)
    expected = expected_ids(letters)

    assert actual == expected, (
        f"Expected {expected}, received {actual}"
    )


def cleanup(client):
    client.query("""
        MATCH (n {claim_id: $claim_id})
        DETACH DELETE n
    """, {"claim_id": CLAIM_ID})


def run_tests():
    passed = 0

    print("=" * 65)
    print("VERICLAIM - EVIDENCE SYNCHRONIZATION TESTS")
    print("=" * 65)
    print(f"Test claim: {CLAIM_ID}\n")

    with Neo4jClient() as client:

        try:
            # T01 - Initial ingestion
            build_graph(make_store(["A", "B", "C"]))
            check_active(client, ["A", "B", "C"])
            passed += 1
            print("[PASS] T01 - Initial ingestion")

            # T02 - Evidence replacement
            build_graph(make_store(["A", "B", "D"]))
            check_active(client, ["A", "B", "D"])
            passed += 1
            print("[PASS] T02 - Evidence replacement")

            # T03 - Evidence removal
            build_graph(make_store(["A"]))
            check_active(client, ["A"])
            passed += 1
            print("[PASS] T03 - Evidence removal")

            # T04 - Empty EvidenceStore
            build_graph(make_store([]))
            check_active(client, [])
            passed += 1
            print("[PASS] T04 - Empty EvidenceStore")

            # T05 - Idempotency
            for _ in range(3):
                build_graph(make_store(["A", "B"]))

            check_active(client, ["A", "B"])

            result = client.query("""
                MATCH (c:Claim {claim_id: $claim_id})
                      -[r:SUPPORTED_BY]->(e:Evidence)
                RETURN count(r) AS relationships,
                       count(DISTINCT e) AS nodes
            """, {"claim_id": CLAIM_ID})

            assert result[0]["relationships"] == 2
            assert result[0]["nodes"] == 2

            passed += 1
            print("[PASS] T05 - Idempotency")

            # T06 - Historical evidence preservation
            historical = historical_evidences(client)

            assert historical == expected_ids(
                ["A", "B", "C", "D"]
            )

            check_active(client, ["A", "B"])

            passed += 1
            print("[PASS] T06 - Historical preservation")

        except Exception as error:
            print(f"\n[FAIL] {error}")
            raise

        finally:
            # T07 - Safe cleanup
            cleanup(client)

            result = client.query("""
                MATCH (n {claim_id: $claim_id})
                RETURN count(n) AS remaining
            """, {"claim_id": CLAIM_ID})

            assert result[0]["remaining"] == 0

            passed += 1
            print("[PASS] T07 - Cleanup")

    print("\n" + "=" * 65)
    print(f"FINAL RESULT: {passed}/7 TESTS PASSED")
    print("=" * 65)


if __name__ == "__main__":
    run_tests()
