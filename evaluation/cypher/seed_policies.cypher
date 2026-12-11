UNWIND $policies AS policy

MERGE (p:Policy {
    policy_id: policy.policy_id
})

SET p.product = policy.product,
    p.effective_from = date(policy.effective_from),
    p.effective_to = date(policy.effective_to),
    p.coverage = policy.coverage,
    p.deductible_eur = policy.deductible_eur

RETURN count(DISTINCT p) AS policies_processed
