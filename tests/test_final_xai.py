from copy import deepcopy
from math import isclose

from src.graph.neo4j_client import Neo4jClient
from src.graph.graph_builder import build_graph

from src.fraud.fraud_agent import FraudAgent

from src.fraud.explanation import (
    retrieve_explanation_paths,
    sanitize_path
)

from tests import test_current_business_facts as business
from tests import test_current_evidence as visual
from tests import test_current_documents as documents

from scripts.generate_r04_fixtures import (
    create_store,
    fact
)


agent = FraudAgent(allow_mock=True)


def get_rule(assessment, rule_id):

    return next(
        rule for rule in assessment.rule_results
        if rule.rule_id == rule_id
    )


def verify_paths(rule, required_types):

    assert rule.status == "triggered"

    assert rule.graph_paths

    assert rule.evidence_ids

    assert rule.source_refs

    assert rule.details["provenance_verified"] is True

    path_types = {
        path["path_type"]
        for path in rule.graph_paths
    }

    assert set(required_types).issubset(path_types)

    covered_evidences = {
        path["evidence_id"]
        for path in rule.graph_paths
    }

    assert covered_evidences == set(rule.evidence_ids)

    for path in rule.graph_paths:

        assert path["verified"] is True

        assert path["claim_id"] == rule.claim_id

    return rule.graph_paths


def expect_rejection(function):

    try:
        function()

    except ValueError:
        return

    raise AssertionError(
        "Invalid explanation was not rejected"
    )


def run_tests():

    passed = 0

    print("=" * 65)
    print("VERICLAIM - FINAL XAI AND PROVENANCE VALIDATION")
    print("=" * 65)

    with Neo4jClient() as client:

        try:

            # Prepare business evidence

            business.seed_business_nodes(client)

            business_store = business.make_store()

            build_graph(business_store)

            business_assessment = agent.evaluate_claim(
                business.CLAIM_ID
            )

            # =====================================
            # T01 - R01 explanation
            # =====================================

            r01 = get_rule(
                business_assessment, "R01"
            )

            verify_paths(r01, {
                "evidence",
                "incident",
                "document",
                "repair_estimate"
            })

            passed += 1

            print("[PASS] T01 - R01 temporal explanation")


            # =====================================
            # T02 - R02 explanation
            # =====================================

            r02 = get_rule(
                business_assessment, "R02"
            )

            verify_paths(r02, {
                "evidence",
                "document",
                "repair_estimate"
            })

            assert isclose(
                business_assessment.raw_score,
                0.55,
                abs_tol=1e-9
            )

            assert isclose(
                business_assessment.score,
                0.50,
                abs_tol=1e-9
            )

            assert business_assessment.adjustments

            passed += 1

            print("[PASS] T02 - R02 financial explanation")


            # =====================================
            # T03 - R03 explanation
            # =====================================

            declared = visual.declaration()

            scratch = visual.detection(
                "ev-vision-scratch",
                5,
                "paint_scratch"
            )

            glass = visual.detection(
                "ev-vision-glass",
                6,
                "broken_glass"
            )

            build_graph(
                visual.make_store([
                    declared,
                    scratch,
                    glass
                ])
            )

            visual_assessment = agent.evaluate_claim(
                visual.CLAIM_ID
            )

            r03 = get_rule(
                visual_assessment, "R03"
            )

            verify_paths(r03, {
                "evidence",
                "damage"
            })

            passed += 1

            print("[PASS] T03 - R03 visual explanation")


            # =====================================
            # T04 - R04 explanation
            # =====================================

            document_store = create_store(
                documents.CLAIM_ID,
                [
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
                ]
            )

            build_graph(document_store)

            document_assessment = agent.evaluate_claim(
                documents.CLAIM_ID
            )

            r04 = get_rule(
                document_assessment, "R04"
            )

            verify_paths(r04, {
                "evidence",
                "document"
            })

            assert len(r04.document_ids) == 2

            passed += 1

            print("[PASS] T04 - R04 document explanation")


            # =====================================
            # T05 - Reject historical evidence
            # =====================================

            build_graph(
                visual.make_store([
                    declared,
                    scratch
                ])
            )

            expect_rejection(
                lambda: retrieve_explanation_paths(
                    client,
                    visual.CLAIM_ID,
                    ["ev-vision-glass"]
                )
            )

            passed += 1

            print("[PASS] T05 - Historical evidence excluded")


            # =====================================
            # T06 - Updated business values
            # =====================================

            updated_store = business.update_evidence(
                business_store,
                "ev-pdf-estimate-date",
                {"estimate_date": "2026-11-18"},
                "Estimate date: 2026-11-18"
            )

            business.create_document(
                "2026-11-18",
                2000.0
            )

            build_graph(updated_store)

            updated_assessment = agent.evaluate_claim(
                business.CLAIM_ID
            )

            updated_r01 = get_rule(
                updated_assessment, "R01"
            )

            verify_paths(updated_r01, {
                "evidence",
                "incident",
                "document",
                "repair_estimate"
            })

            assert "2026-11-18" in updated_r01.explanation

            assert "2026-11-15" not in updated_r01.explanation

            rows = client.query("""
                MATCH (c:Claim {claim_id: $claim_id})
                      -[:SUPPORTED_BY]->(e:Evidence)
                      -[:DESCRIBES]->(r:RepairEstimate)

                WHERE e.evidence_id =
                    'ev-pdf-estimate-date'

                  AND r.claim_id = c.claim_id

                RETURN toString(r.date) AS estimate_date

            """, {
                "claim_id": business.CLAIM_ID
            })

            assert rows == [{
                "estimate_date": "2026-11-18"
            }]

            passed += 1

            print("[PASS] T06 - Current business values")


            # =====================================
            # T07 - Cross-claim isolation
            # =====================================

            expect_rejection(
                lambda: retrieve_explanation_paths(
                    client,
                    business.CLAIM_ID,
                    ["ev-vision-scratch"]
                )
            )

            passed += 1

            print("[PASS] T07 - Cross-claim isolation")


            # =====================================
            # T08 - Invalid explanation rejection
            # =====================================

            invalid_path = deepcopy(
                r01.graph_paths[0]
            )

            invalid_path["path_type"] = (
                "unauthorized_path"
            )

            expect_rejection(
                lambda: sanitize_path(
                    invalid_path,
                    business.CLAIM_ID,
                    r01.evidence_ids
                )
            )

            passed += 1

            print("[PASS] T08 - Invalid path rejected")


            # =====================================
            # T09 - Document provenance
            # =====================================

            assert r04.details[
                "provenance_verified"
            ] is True

            assert len(r04.source_refs) == 2

            assert len(r04.document_ids) == 2

            rows = client.query("""
                MATCH (c:Claim {claim_id: $claim_id})
                      -[:SUPPORTED_BY]->(e:Evidence)
                      -[:SOURCE]->(d:Document)

                WHERE e.evidence_id IN $evidence_ids
                  AND e.claim_id = c.claim_id
                  AND d.claim_id = c.claim_id

                RETURN DISTINCT
                    d.document_id AS document_id,
                    d.file_hash AS file_hash

            """, {
                "claim_id": documents.CLAIM_ID,
                "evidence_ids": r04.evidence_ids
            })

            assert len(rows) == 2

            assert {
                row["document_id"]
                for row in rows
            } == set(r04.document_ids)

            assert all(
                isinstance(row["file_hash"], str)
                and len(row["file_hash"]) == 64
                for row in rows
            )

            passed += 1

            print("[PASS] T09 - Document provenance")


            # =====================================
            # T10 - Explanation after correction
            # =====================================

            corrected_store = business.update_evidence(
                updated_store,
                "ev-pdf-estimate-date",
                {"estimate_date": "2026-11-22"},
                "Estimate date: 2026-11-22"
            )

            corrected_store = business.update_evidence(
                corrected_store,
                "ev-form-declared-amount",
                {"amount_eur": 2000.0},
                "Declared amount: 2000 EUR"
            )

            business.create_document(
                "2026-11-22",
                2000.0
            )

            build_graph(corrected_store)

            corrected_assessment = agent.evaluate_claim(
                business.CLAIM_ID
            )

            for rule_id in ("R01", "R02"):

                rule = get_rule(
                    corrected_assessment,
                    rule_id
                )

                assert rule.status == "not_triggered"

                assert rule.graph_paths == []

                assert rule.contribution == 0.0

            assert corrected_assessment.score == 0.0

            assert corrected_assessment.triggered_rules == []

            assert corrected_assessment.signals == []

            assert corrected_assessment.adjustments == []

            # Unknown rules still require review.
            assert corrected_assessment.review_recommended

            passed += 1

            print("[PASS] T10 - Corrected assessment")


        finally:

            business.cleanup(client)
            visual.cleanup(client)
            documents.cleanup(client)

            print("[INFO] Temporary test data cleaned")


    print("=" * 65)

    print(f"FINAL RESULT: {passed}/10 TESTS PASSED")

    print("=" * 65)


if __name__ == "__main__":
    run_tests()
