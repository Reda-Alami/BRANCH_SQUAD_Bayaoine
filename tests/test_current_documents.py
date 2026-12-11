from uuid import uuid4
import shutil

from scripts.generate_r04_fixtures import (
    create_store,
    fact,
    OUTPUT_DIR
)

from src.graph.graph_builder import build_graph
from src.graph.neo4j_client import Neo4jClient
from src.fraud.rule_engine import evaluate_rules
from src.fraud.fraud_agent import FraudAgent
from src.fraud.explanation import retrieve_explanation_paths


CLAIM_ID = f"TEST-DOCUMENT-{uuid4().hex}"

DOCUMENT_DIR = OUTPUT_DIR / "documents" / CLAIM_ID


def get_r04(client):

    results = evaluate_rules(
        client,
        CLAIM_ID,
        allow_mock=True
    )

    return next(
        result for result in results
        if result["rule_id"] == "R04"
    )


def check_status(result, expected):

    assert result["status"] == expected, (
        f"Expected {expected}, "
        f"received {result['status']}: "
        f"{result.get('explanation')}"
    )


def cleanup(client):

    client.query("""
        MATCH (n {claim_id: $claim_id})
        DETACH DELETE n
    """, {"claim_id": CLAIM_ID})

    if DOCUMENT_DIR.exists():
        shutil.rmtree(DOCUMENT_DIR)


def run_tests():

    passed = 0

    print("=" * 65)
    print("VERICLAIM - CURRENT DOCUMENT EVIDENCE VALIDATION")
    print("=" * 65)

    with Neo4jClient() as client:

        try:

            # ==========================================
            # T01 - Initial document contradiction
            # ==========================================

            store = create_store(CLAIM_ID, [
                fact(
                    "repair_estimate",
                    "vehicle_reference",
                    "VC-01"
                ),
                fact(
                    "accident_report",
                    "vehicle_reference",
                    "VC-02"
                )
            ])

            build_graph(store)

            result = get_r04(client)

            check_status(result, "triggered")

            assert result["provenance_verified"] is True

            assert len(result["document_ids"]) == 2

            assert len(result["evidence_ids"]) == 2

            paths = retrieve_explanation_paths(
                client,
                CLAIM_ID,
                result["evidence_ids"]
            )

            document_paths = [
                path for path in paths
                if path["path_type"] == "document"
            ]

            assert len(document_paths) == 2

            old_document_ids = set(result["document_ids"])

            passed += 1
            print("[PASS] T01 - Initial document contradiction")


            # ==========================================
            # T02 - Exclude inactive document evidence
            # ==========================================

            store["evidences"] = [
                store["evidences"][0]
            ]

            build_graph(store)

            result = get_r04(client)

            check_status(result, "unknown")

            assert result["evidence_ids"] == []

            assert result["provenance_verified"] is False

            rows = client.query("""
                MATCH (e:Evidence {
                    claim_id: $claim_id,
                    evidence_id: 'ev-pdf-document-fact-002'
                })
                RETURN count(e) AS total
            """, {"claim_id": CLAIM_ID})

            assert rows[0]["total"] == 1

            rows = client.query("""
                MATCH (c:Claim {claim_id: $claim_id})
                      -[:SUPPORTED_BY]->(e:Evidence)
                      -[:SOURCE]->(d:Document)

                RETURN e.evidence_id AS evidence_id,
                       d.document_id AS document_id
            """, {"claim_id": CLAIM_ID})

            assert len(rows) == 1

            assert rows[0]["evidence_id"] == (
                "ev-pdf-document-fact-001"
            )

            passed += 1
            print("[PASS] T02 - Inactive document excluded")


            # ==========================================
            # T03 - Update document source and fact
            # ==========================================

            store = create_store(CLAIM_ID, [
                fact(
                    "repair_estimate",
                    "vehicle_reference",
                    "VC-01"
                ),
                fact(
                    "accident_report",
                    "vehicle_reference",
                    "VC-01",
                    document_name="corrected-report.txt"
                )
            ])

            build_graph(store)

            result = get_r04(client)

            check_status(result, "not_triggered")

            assert result["provenance_verified"] is True

            assert len(result["document_ids"]) == 2

            new_document_ids = set(result["document_ids"])

            assert len(
                old_document_ids - new_document_ids
            ) == 1

            assert len(
                new_document_ids - old_document_ids
            ) == 1

            rows = client.query("""
                MATCH (c:Claim {claim_id: $claim_id})
                      -[:SUPPORTED_BY]->(e:Evidence)
                      -[:SOURCE]->(d:Document)

                WHERE e.evidence_id =
                    'ev-pdf-document-fact-002'

                RETURN d.source_path AS source_path
            """, {"claim_id": CLAIM_ID})

            assert len(rows) == 1

            assert rows[0]["source_path"].endswith(
                "corrected-report.txt"
            )

            agent = FraudAgent(allow_mock=True)

            assessment = agent.evaluate_claim(CLAIM_ID)

            rule = next(
                rule for rule in assessment.rule_results
                if rule.rule_id == "R04"
            )

            assert rule.status == "not_triggered"

            passed += 1
            print("[PASS] T03 - Document source updated")

        finally:

            cleanup(client)

            print("[INFO] Temporary graph data cleaned")
            print("[INFO] Temporary documents cleaned")

    print("=" * 65)
    print(f"FINAL RESULT: {passed}/3 TESTS PASSED")
    print("=" * 65)


if __name__ == "__main__":
    run_tests()
