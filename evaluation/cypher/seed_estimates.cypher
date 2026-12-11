UNWIND $estimates AS estimate

WITH estimate
WHERE estimate.claim_id =~ 'CLM-EVAL-[0-9]{4}'
  AND estimate.is_synthetic = true
  AND estimate.is_mock = false

MATCH (c:Claim {
    claim_id: estimate.claim_id
})

WHERE c.is_synthetic = true
  AND c.claim_origin = 'evaluation_dataset'

MERGE (d:Document {
    claim_id: estimate.claim_id,
    document_id: estimate.document_id
})

SET d.source_path = estimate.source_path,
    d.document_type = estimate.document_type,
    d.file_format = estimate.file_format,
    d.file_hash = estimate.file_hash,
    d.is_synthetic = true,
    d.is_mock = false

MERGE (r:RepairEstimate {
    claim_id: estimate.claim_id,
    estimate_id: estimate.estimate_id
})

SET r.date = date(estimate.date),
    r.amount_eur = estimate.amount_eur,
    r.is_synthetic = true

MERGE (c)-[:HAS_DOCUMENT]->(d)

MERGE (d)-[:CONTAINS]->(r)

RETURN count(DISTINCT d) AS documents_processed,
       count(DISTINCT r) AS estimates_processed
