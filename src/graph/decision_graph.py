"""Persist final decisions and explainable reasoning in Neo4j."""

import json
import hashlib

from src.graph.neo4j_client import Neo4jClient
from src.graph.graph_builder import validate_evidence_store


def persist_decision(result):

    claim_id = result["claim_id"]
    decision = result["decision"]
    store = result["evidence_store"]
    fraud = result["fraud_assessment"]

    validate_evidence_store(store)

    if not (
        claim_id == decision["claim_id"]
        == store["claim_id"]
        == fraud["claim_id"]
    ):
        raise ValueError("Decision identity mismatch")

    evidence = {
        e["evidence_id"]: e
        for e in store["evidences"]
    }

    evidence_ids = sorted(set(decision["evidence_ids"]))

    if not set(evidence_ids).issubset(evidence):
        raise ValueError("Invalid decision evidence")

    for citation in decision["citations"]:
        eid = citation["evidence_id"]

        if (
            eid not in evidence
            or citation["source_ref"]
            != evidence[eid].get("source_ref")
        ):
            raise ValueError("Invalid citation provenance")

    if {
        c["evidence_id"] for c in decision["citations"]
    } != set(evidence_ids):
        raise ValueError("Incomplete decision citations")

    clauses = []

    for clause_id in decision["clause_ids"]:

        eid = f"ev-contract-{clause_id.lower()}"
        item = evidence.get(eid)

        if (
            item is None
            or item["source_type"] != "contract"
            or item["attributes"].get("clause_id") != clause_id
            or eid not in evidence_ids
        ):
            raise ValueError("Invalid contract clause")

        version = hashlib.sha256(
            item["claim"].encode("utf-8")
        ).hexdigest()

        clauses.append({
            "clause_id": clause_id,
            "version": version,
            "content": item["claim"],
            "source_ref": item["source_ref"],
            "evidence_id": eid
        })

    signals = []

    for rule in fraud["rule_results"]:

        if rule["status"] != "triggered":
            continue

        if rule["claim_id"] != claim_id:
            raise ValueError("Fraud signal identity mismatch")

        ids = sorted(set(rule["evidence_ids"]))

        if not ids or not set(ids).issubset(evidence):
            raise ValueError("Invalid fraud signal evidence")

        signals.append({
            "rule_id": rule["rule_id"],
            "rule_name": rule["rule_name"],
            "contribution": rule["contribution"],
            "explanation": rule["explanation"],
            "evidence_ids": ids,
            "is_mock": rule.get("is_mock", False),
            "graph_paths_json": json.dumps(
                rule["graph_paths"],
                ensure_ascii=False,
                allow_nan=False
            )
        })

    if {
        s["rule_id"] for s in signals
    } != set(fraud["triggered_rules"]):
        raise ValueError("Fraud signal mismatch")

    contract_evidence = [
        {
            "evidence_id": e["evidence_id"],
            "source_type": e["source_type"],
            "source_ref": e.get("source_ref"),
            "claim": e["claim"],
            "confidence": e["confidence"],
            "attributes_json": json.dumps(
                e["attributes"],
                ensure_ascii=False,
                allow_nan=False
            )
        }
        for e in evidence.values()
        if e["source_type"] == "contract"
    ]

    properties = {
        key: decision[key]
        for key in [
            "coverage_decision",
            "coverage_candidate",
            "route",
            "fraud_score",
            "fraud_risk",
            "assessment_coverage",
            "eligible_amount_eur",
            "deductible_eur",
            "proposed_payment_eur",
            "approved_payment_eur",
            "explanation",
            "review_required"
        ]
    }

    properties.update({
        "decision_id": claim_id + "-DECISION",
        "execution_mode": result["execution_mode"],
        "consistency_status": store["consistency"]["status"],
        "unknown_rules": fraud["unknown_rules"],
        "clause_ids": decision["clause_ids"],
        "evidence_ids": evidence_ids
    })

    def write(transaction):

        def query(cypher, **params):
            return [
                record.data()
                for record in transaction.run(
                    cypher,
                    claim_id=claim_id,
                    **params
                )
            ]

        # Acquire the claim lock.
        rows = query("""
            MATCH (c:Claim {claim_id: $claim_id})
            SET c.decision_sync_at = datetime()
            RETURN count(c) AS count
        """)

        if rows[0]["count"] != 1:
            raise ValueError("Missing or ambiguous claim node")

        # Synchronize contract evidence.
        query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[r:SUPPORTED_BY]->(e:Evidence)
            WHERE e.claim_id = $claim_id
              AND e.source_type = 'contract'
              AND NOT e.evidence_id IN $ids
            DELETE r
        """, ids=[
            e["evidence_id"] for e in contract_evidence
        ])

        query("""
            MATCH (c:Claim {claim_id: $claim_id})
            UNWIND $items AS item
            MERGE (e:Evidence {
                claim_id: $claim_id,
                evidence_id: item.evidence_id
            })
            SET e += item
            MERGE (c)-[:SUPPORTED_BY]->(e)
        """, items=contract_evidence)

        # Verify that every cited evidence is active.
        rows = query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:SUPPORTED_BY]->(e:Evidence)
            WHERE e.claim_id = $claim_id
            RETURN collect(DISTINCT e.evidence_id) AS ids
        """)

        expected = set(evidence)

        if set(rows[0]["ids"]) != expected:
            raise ValueError("Graph evidence synchronization mismatch")

        # Create or update the current decision.
        query("""
            MATCH (c:Claim {claim_id: $claim_id})
            MERGE (d:Decision {claim_id: $claim_id})
            SET d += $properties,
                d.updated_at = datetime()
            MERGE (c)-[:HAS_DECISION]->(d)
        """, properties=properties)

        # Remove previous decision relationships.
        query("""
            MATCH (d:Decision {claim_id: $claim_id})
                  -[r:JUSTIFIED_BY|APPLIES_CLAUSE|HAS_SIGNAL]->()
            DELETE r
        """)

        # Remove outdated signal nodes owned by this claim.
        query("""
            MATCH (s:FraudSignal {claim_id: $claim_id})
            WHERE NOT s.rule_id IN $rule_ids
            DETACH DELETE s
        """, rule_ids=[s["rule_id"] for s in signals])

        # Connect the decision to its active evidence.
        query("""
            MATCH (d:Decision {claim_id: $claim_id})
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:SUPPORTED_BY]->(e:Evidence)
            WHERE e.claim_id = $claim_id
              AND e.evidence_id IN $ids
            MERGE (d)-[:JUSTIFIED_BY]->(e)
        """, ids=evidence_ids)

        # Versioned contract clauses.
        query("""
            MATCH (d:Decision {claim_id: $claim_id})
            UNWIND $clauses AS item
            MERGE (cl:ContractClause {
                clause_id: item.clause_id,
                version: item.version
            })
            SET cl.content = item.content,
                cl.source_ref = item.source_ref,
                cl.is_synthetic = true
            MERGE (d)-[:APPLIES_CLAUSE]->(cl)
        """, clauses=clauses)

        # Persist only triggered fraud signals.
        query("""
            MATCH (d:Decision {claim_id: $claim_id})
            UNWIND $signals AS item
            MERGE (s:FraudSignal {
                claim_id: $claim_id,
                rule_id: item.rule_id
            })
            SET s += item,
                s.status = 'triggered'
            MERGE (d)-[:HAS_SIGNAL]->(s)
        """, signals=signals)

        # Synchronize signal-to-evidence relationships.
        query("""
            MATCH (s:FraudSignal {claim_id: $claim_id})
                  -[r:BASED_ON]->()
            DELETE r
        """)

        query("""
            MATCH (s:FraudSignal {claim_id: $claim_id})
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:SUPPORTED_BY]->(e:Evidence)
            WHERE e.claim_id = $claim_id
              AND e.evidence_id IN s.evidence_ids
            MERGE (s)-[:BASED_ON]->(e)
        """)

    with Neo4jClient() as client:

        if client.database != "vericlaim-integration":
            raise RuntimeError("Unexpected Neo4j database")

        client.execute_write(write)


def invalidate_decision(claim_id):
    """Remove the active decision before claim modification."""

    def write(transaction):

        transaction.run("""
            MATCH (d:Decision {claim_id: $claim_id})
            DETACH DELETE d
        """, claim_id=claim_id).consume()

        transaction.run("""
            MATCH (s:FraudSignal {claim_id: $claim_id})
            DETACH DELETE s
        """, claim_id=claim_id).consume()

        transaction.run("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[r:SUPPORTED_BY]->(e:Evidence)
            WHERE e.claim_id = $claim_id
            DELETE r
        """, claim_id=claim_id).consume()

    with Neo4jClient() as client:

        if client.database != "vericlaim-integration":
            raise RuntimeError("Unexpected Neo4j database")

        client.execute_write(write)
