from uuid import uuid4
from copy import deepcopy
from pathlib import Path
import hashlib
import shutil

from src.graph.graph_builder import build_graph
from src.graph.neo4j_client import Neo4jClient
from src.fraud.rule_engine import evaluate_rules


CLAIM_ID = f"TEST-BUSINESS-{uuid4().hex}"

DOCUMENT_DIR = (
    Path("data/generated/business-tests") / CLAIM_ID
)

DOCUMENT_PATH = DOCUMENT_DIR / "repair-estimate.txt"


def create_document(estimate_date, amount):

    DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)

    DOCUMENT_PATH.write_text(
        f"Date du devis: {estimate_date}\n"
        f"Montant total TTC: {amount} EUR\n",
        encoding="utf-8"
    )

    return hashlib.sha256(
        DOCUMENT_PATH.read_bytes()
    ).hexdigest()


def evidence(evidence_id, source_type,
             source_ref, claim, attributes):

    return {
        "evidence_id": evidence_id,
        "source_type": source_type,
        "source_ref": source_ref,
        "claim": claim,
        "confidence": 1.0,
        "attributes": {
            **attributes,
            "is_synthetic": True
        }
    }


def make_store():

    source = DOCUMENT_PATH.as_posix()

    return {
        "claim_id": CLAIM_ID,
        "domain": "auto",
        "evidences": [

            evidence(
                "ev-form-incident-date",
                "form",
                "mock://form/incident-date",
                "Incident date: 2026-11-20",
                {"incident_date": "2026-11-20"}
            ),

            evidence(
                "ev-form-declared-amount",
                "form",
                "mock://form/declared-amount",
                "Declared amount: 5000 EUR",
                {"amount_eur": 5000.0}
            ),

            evidence(
                "ev-pdf-estimate-date",
                "pdf",
                source + "#Date du devis",
                "Estimate date: 2026-11-15",
                {"estimate_date": "2026-11-15"}
            ),

            evidence(
                "ev-pdf-estimate-amount",
                "pdf",
                source + "#Montant total TTC",
                "Estimate amount: 2000 EUR",
                {"amount_eur": 2000.0}
            )
        ],

        "fraud": {
            "score": 0.0,
            "signals": []
        },

        "consistency": {
            "status": "ambiguous",
            "issues": ["Synthetic business test"]
        }
    }


def seed_business_nodes(client):

    file_hash = create_document(
        "2026-11-15",
        2000.0
    )

    client.query("""
        MERGE (c:Claim {claim_id: $claim_id})

        SET c.domain = 'auto',
            c.estimated_amount_eur = 5000.0,
            c.is_synthetic = true

        MERGE (i:Incident {
            claim_id: $claim_id,
            incident_id: $claim_id + '-INC-001'
        })

        SET i.date = date('2026-11-20'),
            i.type = 'collision'

        MERGE (c)-[:REPORTS]->(i)

        MERGE (d:Document {
            claim_id: $claim_id,
            document_id: $claim_id + '-DOC-001'
        })

        SET d.source_path = $source_path,
            d.document_type = 'repair_estimate',
            d.file_hash = $file_hash,
            d.is_synthetic = true

        MERGE (r:RepairEstimate {
            claim_id: $claim_id,
            estimate_id: $claim_id + '-EST-001'
        })

        SET r.date = date('2026-11-15'),
            r.amount_eur = 2000.0,
            r.is_synthetic = true

        MERGE (c)-[:HAS_DOCUMENT]->(d)
        MERGE (d)-[:CONTAINS]->(r)

        RETURN c.claim_id AS claim_id

    """, {
        "claim_id": CLAIM_ID,
        "source_path": DOCUMENT_PATH.as_posix(),
        "file_hash": file_hash
    })


def get_rule(client, rule_id):

    results = evaluate_rules(
        client,
        CLAIM_ID,
        allow_mock=True
    )

    return next(
        result for result in results
        if result["rule_id"] == rule_id
    )


def update_evidence(store, evidence_id,
                    attributes, claim):

    updated = deepcopy(store)

    for item in updated["evidences"]:

        if item["evidence_id"] == evidence_id:

            item["attributes"].update(attributes)
            item["claim"] = claim

            return updated

    raise ValueError("Evidence not found")


def remove_evidence(store, evidence_id):

    updated = deepcopy(store)

    updated["evidences"] = [
        item for item in updated["evidences"]
        if item["evidence_id"] != evidence_id
    ]

    return updated


def check(client, name, rule_id, expected):

    result = get_rule(client, rule_id)

    actual = result["status"]

    if actual == expected:

        print(f"[PASS] {name}")
        return True

    print(f"[FAIL] {name}")
    print(f"       Expected: {expected}")
    print(f"       Actual:   {actual}")
    print(f"       Explanation: {result.get('explanation')}")

    return False


def cleanup(client):

    client.query("""
        MATCH (n {claim_id: $claim_id})
        DETACH DELETE n
    """, {"claim_id": CLAIM_ID})

    if DOCUMENT_DIR.exists():
        shutil.rmtree(DOCUMENT_DIR)


def run_tests():

    results = []

    print("=" * 65)
    print("VERICLAIM - CURRENT BUSINESS FACTS VALIDATION")
    print("=" * 65)

    with Neo4jClient() as client:

        try:

            seed_business_nodes(client)

            original = make_store()

            build_graph(original)

            # T01 - Initial temporal inconsistency

            results.append(check(
                client,
                "T01 - Initial temporal inconsistency",
                "R01",
                "triggered"
            ))

            # T02 - Correct estimate date

            corrected_date = update_evidence(
                original,
                "ev-pdf-estimate-date",
                {"estimate_date": "2026-11-22"},
                "Estimate date: 2026-11-22"
            )

            create_document("2026-11-22", 2000.0)

            build_graph(corrected_date)

            results.append(check(
                client,
                "T02 - Corrected estimate date",
                "R01",
                "not_triggered"
            ))

            # T03 - Remove temporal evidence

            without_date = remove_evidence(
                corrected_date,
                "ev-pdf-estimate-date"
            )

            build_graph(without_date)

            results.append(check(
                client,
                "T03 - Inactive temporal evidence",
                "R01",
                "unknown"
            ))

            # T04 - Initial financial inconsistency

            results.append(check(
                client,
                "T04 - Initial financial inconsistency",
                "R02",
                "triggered"
            ))

            # T05 - Correct declared amount

            corrected_amount = update_evidence(
                without_date,
                "ev-form-declared-amount",
                {"amount_eur": 2000.0},
                "Declared amount: 2000 EUR"
            )

            build_graph(corrected_amount)

            results.append(check(
                client,
                "T05 - Corrected declared amount",
                "R02",
                "not_triggered"
            ))

            # T06 - Remove financial evidence

            without_amount = remove_evidence(
                corrected_amount,
                "ev-pdf-estimate-amount"
            )

            build_graph(without_amount)

            results.append(check(
                client,
                "T06 - Inactive financial evidence",
                "R02",
                "unknown"
            ))

        finally:

            cleanup(client)

            print("[INFO] Temporary graph data cleaned")
            print("[INFO] Temporary documents cleaned")

    passed = sum(results)

    print("=" * 65)
    print(f"FINAL RESULT: {passed}/6 TESTS PASSED")
    print(f"FAILED TESTS: {6 - passed}")
    print("=" * 65)

    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    run_tests()
