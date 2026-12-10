// ============================================
// VeriClaim - Synthetic Knowledge Graph Seed
// ============================================

// Create insurance policy nodes
UNWIND $policies AS policy

MERGE (p:Policy {policy_id: policy.policy_id})

SET p.product = policy.product,
    p.effective_from = date(policy.effective_from),
    p.effective_to = date(policy.effective_to),
    p.coverage = policy.coverage,
    p.deductible_eur = policy.deductible_eur

WITH count(DISTINCT p) AS policies_processed

// Create claim nodes
UNWIND $claims AS claim

MERGE (c:Claim {claim_id: claim.claim_id})

SET c.domain = "auto",
    c.estimated_amount_eur = claim.estimated_amount_eur,
    c.reported_by = claim.reported_by,
    c.is_synthetic = true

// Create incident nodes
MERGE (i:Incident {
    claim_id: claim.claim_id,
    incident_id: claim.claim_id + "-INC-001"
})

SET i.date = date(claim.incident.date),
    i.type = claim.incident.type,
    i.description = claim.incident.description

// Connect claims to incidents
MERGE (c)-[:REPORTS]->(i)

// Find the associated insurance policy
MATCH (p:Policy {policy_id: claim.policy_id})

// Connect claims to policies
MERGE (c)-[:UNDER_POLICY]->(p)

RETURN count(DISTINCT c) AS claims_processed,
       count(DISTINCT i) AS incidents_processed,
       policies_processed,
       count(DISTINCT p) AS policies_linked;


// ============================================
// Synthetic repair documents and estimates
// ============================================

UNWIND $estimates AS estimate

MATCH (c:Claim {claim_id: estimate.claim_id})

// Create the source document
MERGE (d:Document {
    claim_id: estimate.claim_id,
    document_id: estimate.document_id
})

SET d.source_path = estimate.source_path,
    d.document_type = "repair_estimate",
    d.file_format = "txt",
    d.file_hash = estimate.file_hash,
    d.is_synthetic = true

// Create the structured repair estimate
MERGE (r:RepairEstimate {
    claim_id: estimate.claim_id,
    estimate_id: estimate.estimate_id
})

SET r.reference = estimate.reference,
    r.date = date(estimate.date),
    r.amount_eur = estimate.amount_eur,
    r.repair_zone = estimate.repair_zone,
    r.is_synthetic = true

// Create relationships
MERGE (c)-[:HAS_DOCUMENT]->(d)
MERGE (d)-[:CONTAINS]->(r)

RETURN count(DISTINCT d) AS documents_processed,
       count(DISTINCT r) AS estimates_processed;