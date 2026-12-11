"""Create business entities for user-created claims."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def prepare_dynamic_claim(store, claim):

    if claim is None:
        return None

    claim_id = claim["claim_id"]

    if claim_id != store["claim_id"]:
        raise ValueError("Claim identity mismatch")

    if not re.fullmatch(r"CLM-NEW-[A-F0-9]{32}", claim_id):
        raise ValueError("Invalid dynamic claim identifier")

    policies = json.loads(
        (ROOT / "data/synthetic-dataset/policies.json").read_text()
    )

    policy = next(
        (p for p in policies
         if p["policy_id"] == claim["policy_id"]),
        None
    )

    if policy is None:
        raise ValueError("Unknown policy")

    return {
        "claim_id": claim_id,
        "incident_id": claim_id + "-INC-001",
        "incident_date": claim["incident"]["date"],
        "incident_type": claim["incident"]["type"],
        "description": claim["incident"]["description"],
        "location": claim["incident"].get("location"),
        "amount": claim["estimated_amount_eur"],
        "policy": policy
    }


def create_dynamic_entities(client, data):

    if data is None:
        return

    client.query("""
        MATCH (c:Claim {claim_id: $claim_id})

        SET c.estimated_amount_eur = $amount,
            c.claim_origin = 'user_created',
            c.policy_context = 'synthetic_demo'

        MERGE (i:Incident {incident_id: $incident_id})

        SET i.claim_id = $claim_id,
            i.date = date($incident_date),
            i.type = $incident_type,
            i.description = $description,
            i.location = $location

        MERGE (c)-[:REPORTS]->(i)

        MERGE (p:Policy {policy_id: $policy.policy_id})

        ON CREATE SET
            p.product = $policy.product,
            p.effective_from = date($policy.effective_from),
            p.effective_to = date($policy.effective_to),
            p.coverage = $policy.coverage,
            p.deductible_eur = $policy.deductible_eur

        MERGE (c)-[:UNDER_POLICY]->(p)

    """, data)
