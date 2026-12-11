MATCH (c:Claim)-[rel]->(entity)

WHERE c.claim_id =~ 'CLM-EVAL-[0-9]{4}'
  AND entity.claim_id IS NOT NULL
  AND entity.claim_id <> c.claim_id

RETURN c.claim_id AS claim_id,
       type(rel) AS relationship,
       labels(entity) AS entity_labels,
       entity.claim_id AS foreign_claim_id
