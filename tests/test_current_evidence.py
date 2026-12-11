from uuid import uuid4

from src.graph.graph_builder import build_graph
from src.graph.neo4j_client import Neo4jClient
from src.fraud.rule_engine import evaluate_rules
from src.fraud.fraud_agent import FraudAgent
from src.fraud.explanation import retrieve_explanation_paths


CLAIM_ID = f"TEST-CURRENT-{uuid4().hex}"
OTHER_CLAIM_ID = f"TEST-CURRENT-{uuid4().hex}"


def declaration():
    return {
        "evidence_id": "ev-form-declared-damage",
        "source_type": "form",
        "source_ref": "mock://form/damage",
        "claim": "Declared paint scratch",
        "confidence": 1.0,
        "attributes": {
            "declared_damage_types": ["paint_scratch"],
            "declaration_exhaustive": True,
            "is_mock": True
        }
    }


def detection(evidence_id, class_id, damage_type):
    return {
        "evidence_id": evidence_id,
        "source_type": "image",
        "source_ref": f"mock://vision/{evidence_id}",
        "claim": f"Detected {damage_type}",
        "confidence": 1.0,
        "attributes": {
            "class_id": class_id,
            "damage_type": damage_type,
            "bounding_box": [10, 20, 100, 120],
            "mask_area_ratio": 0.15,
            "same_vehicle_confirmed": True,
            "same_incident_confirmed": True,
            "comparison_scope_confirmed": True,
            "image_coverage_adequate": True,
            "is_mock": True
        }
    }


def make_store(evidences, claim_id=CLAIM_ID):
    return {
        "claim_id": claim_id,
        "domain": "auto",
        "evidences": evidences,
        "fraud": {
            "score": 0.0,
            "signals": []
        },
        "consistency": {
            "status": "consistent",
            "issues": []
        }
    }


def get_r03(client):
    results = evaluate_rules(
        client,
        CLAIM_ID,
        allow_mock=True
    )

    return next(
        result for result in results
        if result["rule_id"] == "R03"
    )


def check_status(result, expected):
    assert result["status"] == expected, (
        f"Expected {expected}, "
        f"received {result['status']}: "
        f"{result.get('explanation')}"
    )


def cleanup(client):
    client.query("""
        MATCH (n)
        WHERE n.claim_id IN $claim_ids
        DETACH DELETE n
    """, {
        "claim_ids": [CLAIM_ID, OTHER_CLAIM_ID]
    })


def run_tests():

    passed = 0

    print("=" * 65)
    print("VERICLAIM - CURRENT VISUAL EVIDENCE VALIDATION")
    print("=" * 65)

    declared = declaration()

    scratch = detection(
        "ev-vision-scratch",
        5,
        "paint_scratch"
    )

    glass = detection(
        "ev-vision-glass",
        6,
        "broken_glass"
    )

    with Neo4jClient() as client:

        try:

            # T01 - Initial visual inconsistency
            build_graph(make_store([
                declared,
                scratch,
                glass
            ]))

            result = get_r03(client)

            check_status(result, "triggered")

            assert result["provenance_verified"] is True

            assert "ev-vision-glass" in result["evidence_ids"]

            paths = retrieve_explanation_paths(
                client,
                CLAIM_ID,
                result["evidence_ids"]
            )

            assert any(
                path["path_type"] == "damage"
                and path["evidence_id"] == "ev-vision-glass"
                for path in paths
            )

            passed += 1
            print("[PASS] T01 - Initial visual inconsistency")


            # T02 - Exclude inactive visual evidence
            build_graph(make_store([
                declared,
                scratch
            ]))

            result = get_r03(client)

            check_status(result, "not_triggered")

            assert "ev-vision-glass" not in result["evidence_ids"]

            assert result["provenance_verified"] is True

            history = client.query("""
                MATCH (e:Evidence {
                    claim_id: $claim_id,
                    evidence_id: 'ev-vision-glass'
                })
                RETURN count(e) AS total
            """, {"claim_id": CLAIM_ID})

            assert history[0]["total"] == 1

            passed += 1
            print("[PASS] T02 - Inactive evidence excluded")


            # T03 - Update derived damage relationship
            updated = detection(
                "ev-vision-scratch",
                6,
                "broken_glass"
            )

            build_graph(make_store([
                declared,
                updated
            ]))

            result = get_r03(client)

            check_status(result, "triggered")

            assert result["unexpected_damage_types"] == [
                "broken_glass"
            ]

            rows = client.query("""
                MATCH (c:Claim {claim_id: $claim_id})
                      -[:SUPPORTED_BY]->(e:Evidence)
                      -[:DETECTS]->(d:Damage)

                WHERE e.evidence_id = 'ev-vision-scratch'

                RETURN d.damage_type AS damage_type,
                       d.class_id AS class_id
            """, {"claim_id": CLAIM_ID})

            assert len(rows) == 1
            assert rows[0]["damage_type"] == "broken_glass"
            assert rows[0]["class_id"] == 6

            passed += 1
            print("[PASS] T03 - Derived damage updated")


            # T04 - Cross-claim isolation
            build_graph(make_store(
                [declared, glass],
                claim_id=OTHER_CLAIM_ID
            ))

            build_graph(make_store([
                declared,
                scratch
            ]))

            result = get_r03(client)

            check_status(result, "not_triggered")

            assert "ev-vision-glass" not in result["evidence_ids"]

            agent = FraudAgent(allow_mock=True)

            assessment = agent.evaluate_claim(CLAIM_ID)

            assert assessment.claim_id == CLAIM_ID

            rule = next(
                rule for rule in assessment.rule_results
                if rule.rule_id == "R03"
            )

            assert rule.status == "not_triggered"

            passed += 1
            print("[PASS] T04 - Cross-claim isolation")

        finally:

            cleanup(client)

            print("[INFO] Temporary test data cleaned")


    print("=" * 65)
    print(f"FINAL RESULT: {passed}/4 TESTS PASSED")
    print("=" * 65)


if __name__ == "__main__":
    run_tests()
