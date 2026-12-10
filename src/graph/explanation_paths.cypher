// Retrieve verified explanation paths for a claim.

MATCH p = (c:Claim {claim_id: $claim_id})
          -[:SUPPORTED_BY]->(e:Evidence)

WHERE e.claim_id = c.claim_id
  AND e.evidence_id IN $evidence_ids

RETURN
    e.evidence_id AS evidence_id,
    'evidence' AS path_type,
    [n IN nodes(p) | {
        labels: labels(n),
        properties: properties(n)
    }] AS nodes,
    [r IN relationships(p) | type(r)] AS relationships

UNION ALL

MATCH p = (c:Claim {claim_id: $claim_id})
          -[:SUPPORTED_BY]->(e:Evidence)
          -[:DESCRIBES]->(i:Incident)

WHERE e.claim_id = c.claim_id
  AND i.claim_id = c.claim_id
  AND e.evidence_id IN $evidence_ids

RETURN
    e.evidence_id AS evidence_id,
    'incident' AS path_type,
    [n IN nodes(p) | {
        labels: labels(n),
        properties: properties(n)
    }] AS nodes,
    [r IN relationships(p) | type(r)] AS relationships

UNION ALL

MATCH p = (c:Claim {claim_id: $claim_id})
          -[:SUPPORTED_BY]->(e:Evidence)
          -[:SOURCE]->(d:Document)

WHERE e.claim_id = c.claim_id
  AND d.claim_id = c.claim_id
  AND e.evidence_id IN $evidence_ids
  AND (c)-[:HAS_DOCUMENT]->(d)

RETURN
    e.evidence_id AS evidence_id,
    'document' AS path_type,
    [n IN nodes(p) | {
        labels: labels(n),
        properties: properties(n)
    }] AS nodes,
    [r IN relationships(p) | type(r)] AS relationships

UNION ALL

MATCH p = (c:Claim {claim_id: $claim_id})
          -[:SUPPORTED_BY]->(e:Evidence)
          -[:SOURCE]->(d:Document)
          -[:CONTAINS]->(r:RepairEstimate)

WHERE e.claim_id = c.claim_id
  AND d.claim_id = c.claim_id
  AND r.claim_id = c.claim_id
  AND e.evidence_id IN $evidence_ids
  AND (c)-[:HAS_DOCUMENT]->(d)
  AND (e)-[:DESCRIBES]->(r)

RETURN
    e.evidence_id AS evidence_id,
    'repair_estimate' AS path_type,
    [n IN nodes(p) | {
        labels: labels(n),
        properties: properties(n)
    }] AS nodes,
    [rel IN relationships(p) | type(rel)] AS relationships

UNION ALL

MATCH p = (c:Claim {claim_id: $claim_id})
          -[:SUPPORTED_BY]->(e:Evidence)
          -[:DETECTS]->(d:Damage)

WHERE e.claim_id = c.claim_id
  AND d.claim_id = c.claim_id
  AND e.evidence_id IN $evidence_ids

RETURN
    e.evidence_id AS evidence_id,
    'damage' AS path_type,
    [n IN nodes(p) | {
        labels: labels(n),
        properties: properties(n)
    }] AS nodes,
    [r IN relationships(p) | type(r)] AS relationships;