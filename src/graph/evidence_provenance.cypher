// Retrieve claim-scoped evidence provenance.

MATCH (c:Claim {claim_id: $claim_id})
      -[:SUPPORTED_BY]->(e:Evidence)

WHERE e.claim_id = c.claim_id
  AND e.evidence_id IN $evidence_ids

OPTIONAL MATCH (e)-[:SOURCE]->(d:Document)

WHERE d.claim_id = c.claim_id
  AND (c)-[:HAS_DOCUMENT]->(d)

RETURN
    c.claim_id AS claim_id,
    e.evidence_id AS evidence_id,
    e.source_type AS source_type,
    e.source_ref AS source_ref,
    e.confidence AS confidence,
    e.attributes_json AS attributes_json,

    c.is_synthetic AS claim_is_synthetic,

    collect(DISTINCT d {
        .document_id,
        .document_type,
        .source_path,
        .file_hash,
        .is_mock,
        .is_synthetic
    }) AS documents

ORDER BY evidence_id;