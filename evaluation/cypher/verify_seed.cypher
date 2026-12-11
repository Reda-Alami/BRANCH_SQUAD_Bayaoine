MATCH (c:Claim)

WHERE c.claim_id =~ 'CLM-EVAL-[0-9]{4}'
  AND c.claim_origin = 'evaluation_dataset'

OPTIONAL MATCH (c)-[:REPORTS]->(i:Incident)

OPTIONAL MATCH (c)-[:UNDER_POLICY]->(p:Policy)

OPTIONAL MATCH (c)-[:HAS_DOCUMENT]->(d:Document)
                  -[:CONTAINS]->(r:RepairEstimate)

RETURN count(DISTINCT c) AS claims,
       count(DISTINCT i) AS incidents,
       count(DISTINCT p) AS policies,
       count(DISTINCT d) AS estimate_documents,
       count(DISTINCT r) AS repair_estimates
