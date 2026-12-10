from copy import deepcopy
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
import hashlib
import traceback

from src.graph.neo4j_client import Neo4jClient
from src.graph.graph_builder import build_graph

from tests import test_current_business_facts as business


CLAIM_ID = business.CLAIM_ID


def snapshot(client):
    """Capture claim nodes and relationships."""

    nodes = client.query("""
        MATCH (n {claim_id: $claim_id})
        RETURN elementId(n) AS node_id,
               labels(n) AS labels,
               properties(n) AS properties
        ORDER BY node_id
    """, {"claim_id": CLAIM_ID})

    relationships = client.query("""
        MATCH (a {claim_id: $claim_id})-[r]->(b)
        RETURN elementId(a) AS source,
               elementId(b) AS target,
               type(r) AS relationship,
               properties(r) AS properties
        ORDER BY source, target, relationship
    """, {"claim_id": CLAIM_ID})

    return {
        "nodes": nodes,
        "relationships": relationships
    }


def expect_error(function, error_type=ValueError):

    try:
        function()

    except error_type:
        return

    raise AssertionError(
        f"Expected {error_type.__name__}"
    )


def get_document_hash(client):

    rows = client.query("""
        MATCH (c:Claim {claim_id: $claim_id})
              -[:SUPPORTED_BY]->(e:Evidence)
              -[:SOURCE]->(d:Document)

        WHERE e.evidence_id = 'ev-pdf-estimate-date'
          AND e.claim_id = c.claim_id
          AND d.claim_id = c.claim_id

        RETURN DISTINCT
            d.document_id AS document_id,
            d.source_path AS source_path,
            d.file_hash AS file_hash
    """, {"claim_id": CLAIM_ID})

    assert len(rows) == 1

    return rows[0]


def verify_document_hash(client):

    document = get_document_hash(client)

    file_path = Path(document["source_path"])

    assert file_path.is_file()

    actual_hash = hashlib.sha256(
        file_path.read_bytes()
    ).hexdigest()

    assert document["file_hash"] == actual_hash, (
        "Document hash mismatch\n"
        f"Graph: {document['file_hash']}\n"
        f"File:  {actual_hash}"
    )

    return actual_hash


def run_tests():

    results = []

    print("=" * 65)
    print("VERICLAIM - ATOMICITY AND DATA INTEGRITY")
    print("=" * 65)

    with Neo4jClient() as client:

        try:

            business.seed_business_nodes(client)

            original = business.make_store()

            build_graph(original)

            initial_snapshot = snapshot(client)

            def run(name, function):

                try:
                    function()
                    results.append(True)
                    print(f"[PASS] {name}")

                except Exception as exc:
                    results.append(False)
                    print(f"[FAIL] {name}")
                    print(f"       {type(exc).__name__}: {exc}")
                    traceback.print_exc()


            # =====================================
            # T01 - Invalid date
            # =====================================

            def test_invalid_date():

                invalid = business.update_evidence(
                    original,
                    "ev-form-incident-date",
                    {"incident_date": "2026-02-30"},
                    "Invalid incident date"
                )

                expect_error(
                    lambda: build_graph(invalid)
                )

                assert snapshot(client) == initial_snapshot

            run("T01 - Invalid date rejected",
                test_invalid_date)


            # =====================================
            # T02 - Negative amount
            # =====================================

            def test_negative_amount():

                invalid = business.update_evidence(
                    original,
                    "ev-form-declared-amount",
                    {"amount_eur": -1000.0},
                    "Invalid negative amount"
                )

                expect_error(
                    lambda: build_graph(invalid)
                )

                assert snapshot(client) == initial_snapshot

            run("T02 - Negative amount rejected",
                test_negative_amount)


            # =====================================
            # T03 - Non-numeric amount
            # =====================================

            def test_invalid_amount():

                invalid = business.update_evidence(
                    original,
                    "ev-form-declared-amount",
                    {"amount_eur": "invalid"},
                    "Invalid amount"
                )

                expect_error(
                    lambda: build_graph(invalid)
                )

                assert snapshot(client) == initial_snapshot

            run("T03 - Non-numeric amount rejected",
                test_invalid_amount)


            # =====================================
            # T04 - Incorrect source type
            # =====================================

            def test_invalid_source():

                invalid = deepcopy(original)

                for evidence in invalid["evidences"]:

                    if evidence["evidence_id"] == (
                        "ev-form-incident-date"
                    ):
                        evidence["source_type"] = "pdf"

                expect_error(
                    lambda: build_graph(invalid)
                )

                assert snapshot(client) == initial_snapshot

            run("T04 - Incorrect source rejected",
                test_invalid_source)


            # =====================================
            # T05 - Transaction rollback
            # =====================================

            def test_rollback():

                updated = business.update_evidence(
                    original,
                    "ev-form-declared-amount",
                    {"amount_eur": 9000.0},
                    "Declared amount: 9000 EUR"
                )

                before = snapshot(client)

                def injected_failure(*args, **kwargs):

                    raise RuntimeError(
                        "Injected transaction failure"
                    )

                with patch(
                    "src.graph.graph_builder.link_damages",
                    side_effect=injected_failure
                ):

                    expect_error(
                        lambda: build_graph(updated),
                        RuntimeError
                    )

                after = snapshot(client)

                assert before == after, (
                    "Partial graph changes survived rollback"
                )

            run("T05 - Atomic transaction rollback",
                test_rollback)


            # =====================================
            # T06 - Graph preservation
            # =====================================

            def test_graph_preservation():

                assert snapshot(client) == initial_snapshot

                r01 = business.get_rule(client, "R01")
                r02 = business.get_rule(client, "R02")

                assert r01["status"] == "triggered"
                assert r02["status"] == "triggered"

            run("T06 - Original graph preserved",
                test_graph_preservation)


            # =====================================
            # T07 - Initial SHA-256 integrity
            # =====================================

            def test_initial_hash():

                verify_document_hash(client)

            run("T07 - Initial SHA-256 integrity",
                test_initial_hash)


            # =====================================
            # T08 - Updated document hash
            # =====================================

            def test_updated_hash():

                before = get_document_hash(client)

                try:

                    updated = business.update_evidence(
                        original,
                        "ev-pdf-estimate-date",
                        {"estimate_date": "2026-11-22"},
                        "Estimate date: 2026-11-22"
                    )

                    business.create_document(
                        "2026-11-22",
                        2000.0
                    )

                    build_graph(updated)

                    actual_hash = verify_document_hash(client)

                    after = get_document_hash(client)

                    assert actual_hash != before["file_hash"]

                    assert (
                        before["document_id"]
                        == after["document_id"]
                    )

                finally:

                    business.create_document(
                        "2026-11-15",
                        2000.0
                    )

                    build_graph(original)

            run("T08 - Updated SHA-256 integrity",
                test_updated_hash)


            # =====================================
            # T09 - Concurrent ingestion
            # =====================================

            def test_concurrency():

                store_a = business.update_evidence(
                    original,
                    "ev-form-declared-amount",
                    {"amount_eur": 7000.0},
                    "Declared amount: 7000 EUR"
                )

                store_b = business.update_evidence(
                    original,
                    "ev-form-declared-amount",
                    {"amount_eur": 2000.0},
                    "Declared amount: 2000 EUR"
                )

                store_a = business.remove_evidence(
                    store_a,
                    "ev-pdf-estimate-amount"
                )

                store_b = business.remove_evidence(
                    store_b,
                    "ev-pdf-estimate-date"
                )

                expected = []

                for store in (store_a, store_b):

                    expected.append({
                        "evidence_ids": sorted(
                            e["evidence_id"]
                            for e in store["evidences"]
                        ),
                        "amount": next(
                            e["attributes"]["amount_eur"]
                            for e in store["evidences"]
                            if e["evidence_id"] ==
                            "ev-form-declared-amount"
                        )
                    })

                try:

                    for _ in range(5):

                        barrier = Barrier(2)

                        def ingest(store):

                            barrier.wait(timeout=30)

                            build_graph(store)

                        with ThreadPoolExecutor(
                            max_workers=2
                        ) as executor:

                            futures = [
                                executor.submit(ingest, store_a),
                                executor.submit(ingest, store_b)
                            ]

                            for future in futures:
                                future.result(timeout=120)

                        rows = client.query("""
                            MATCH (c:Claim {
                                claim_id: $claim_id
                            })-[:SUPPORTED_BY]->(e:Evidence)

                            WHERE e.claim_id = c.claim_id

                            RETURN
                                c.estimated_amount_eur AS amount,
                                collect(e.evidence_id) AS evidence_ids
                        """, {"claim_id": CLAIM_ID})

                        assert len(rows) == 1

                        actual = {
                            "amount": rows[0]["amount"],
                            "evidence_ids": sorted(
                                rows[0]["evidence_ids"]
                            )
                        }

                        assert actual in expected, (
                            "Mixed concurrent graph state"
                        )

                finally:

                    build_graph(original)

            run("T09 - Concurrent ingestion consistency",
                test_concurrency)


            # =====================================
            # T10 - Business idempotency
            # =====================================

            def test_idempotency():

                build_graph(original)

                before = snapshot(client)

                for _ in range(3):

                    build_graph(original)

                after = snapshot(client)

                assert before == after, (
                    "Repeated ingestion changed graph state"
                )

            run("T10 - Business facts idempotency",
                test_idempotency)


        finally:

            business.cleanup(client)

            print("[INFO] Temporary graph data cleaned")
            print("[INFO] Temporary documents cleaned")


    passed = sum(results)

    print("=" * 65)

    print(f"FINAL RESULT: {passed}/10 TESTS PASSED")
    print(f"FAILED TESTS: {10 - passed}")

    print("=" * 65)

    if passed != 10:

        raise SystemExit(1)


if __name__ == "__main__":
    run_tests()
