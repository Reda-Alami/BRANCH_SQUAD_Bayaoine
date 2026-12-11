UNWIND $claims AS claim

WITH claim
WHERE claim.claim_id =~ 'CLM-EVAL-[0-9]{4}'
  AND claim.is_synthetic = true

MATCH (p:Policy {
    policy_id: claim.policy_id
})

MERGE (c:Claim {
    claim_id: claim.claim_id
})

SET c.domain = claim.domain,
    c.reported_by = claim.reported_by,
    c.estimated_amount_eur = claim.estimated_amount_eur,
    c.is_synthetic = true,
    c.claim_origin = 'evaluation_dataset',
    c.source_ref = claim.source_ref

MERGE (i:Incident {
    claim_id: claim.claim_id,
    incident_id: claim.claim_id + '-INC-001'
})

SET i.date = date(claim.incident.date),
    i.type = claim.incident.type,
    i.description = claim.incident.description

MERGE (c)-[:REPORTS]->(i)

MERGE (c)-[:UNDER_POLICY]->(p)

RETURN count(DISTINCT c) AS claims_processed,
       count(DISTINCT i) AS incidents_processed
