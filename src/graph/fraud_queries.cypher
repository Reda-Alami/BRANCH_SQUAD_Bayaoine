// ==================================================
// R01 - Temporal inconsistency
// Detect repair estimates dated before the incident.
// ==================================================

MATCH (c:Claim {claim_id: $claim_id})

OPTIONAL MATCH (c)-[:REPORTS]->(i:Incident)
WHERE i.claim_id = c.claim_id

OPTIONAL MATCH (c)-[:HAS_DOCUMENT]->(d:Document)
                 -[:CONTAINS]->(r:RepairEstimate)
WHERE d.claim_id = c.claim_id
  AND r.claim_id = c.claim_id
  AND EXISTS {
      MATCH (c)-[:SUPPORTED_BY]->(active:Evidence)
            -[:SOURCE]->(d)
      WHERE active.claim_id = c.claim_id
        AND active.evidence_id = 'ev-pdf-estimate-date'
        AND (active)-[:DESCRIBES]->(r)
  }

OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(ei:Evidence)
               -[:DESCRIBES]->(i)
WHERE ei.claim_id = c.claim_id
  AND ei.evidence_id = 'ev-form-incident-date'

OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(er:Evidence)
               -[:DESCRIBES]->(r)
WHERE er.claim_id = c.claim_id
  AND er.evidence_id = 'ev-pdf-estimate-date'
  AND (er)-[:SOURCE]->(d)

WITH c, i, r, ei, er,
     date(i.date) AS incident_date,
     date(r.date) AS estimate_date

RETURN
    c.claim_id AS claim_id,
    'R01' AS rule_id,
    'Temporal inconsistency' AS rule_name,

    CASE
        WHEN incident_date IS NULL
          OR estimate_date IS NULL
          OR ei IS NULL
          OR er IS NULL
            THEN 'unknown'

        WHEN estimate_date < incident_date
            THEN 'triggered'

        ELSE 'not_triggered'
    END AS status,

    toString(incident_date) AS incident_date,
    toString(estimate_date) AS estimate_date,

    CASE
        WHEN incident_date IS NOT NULL
         AND estimate_date IS NOT NULL
            THEN duration.inDays(
                estimate_date,
                incident_date
            ).days

        ELSE null
    END AS days_before_incident,

    [id IN [
        ei.evidence_id,
        er.evidence_id
    ] WHERE id IS NOT NULL] AS evidence_ids,

    [ref IN [
        ei.source_ref,
        er.source_ref
    ] WHERE ref IS NOT NULL] AS source_refs;

    // ==================================================
// R02 - Financial inconsistency
// Compare declared and documented repair amounts.
// ==================================================

MATCH (c:Claim {claim_id: $claim_id})

OPTIONAL MATCH (c)-[:HAS_DOCUMENT]->(d:Document)
                 -[:CONTAINS]->(r:RepairEstimate)

WHERE d.claim_id = c.claim_id
  AND r.claim_id = c.claim_id
  AND EXISTS {
      MATCH (c)-[:SUPPORTED_BY]->(active:Evidence)
            -[:SOURCE]->(d)
      WHERE active.claim_id = c.claim_id
        AND active.evidence_id = 'ev-pdf-estimate-amount'
        AND (active)-[:DESCRIBES]->(r)
  }

OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(ef:Evidence)

WHERE ef.claim_id = c.claim_id
  AND ef.source_type = 'form'
  AND ef.evidence_id = 'ev-form-declared-amount'

OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(er:Evidence)
                 -[:DESCRIBES]->(r)

WHERE er.claim_id = c.claim_id
  AND er.source_type = 'pdf'
  AND er.evidence_id = 'ev-pdf-estimate-amount'
  AND (er)-[:SOURCE]->(d)

WITH c, ef, er,
     toFloat(c.estimated_amount_eur) AS declared_amount,
     toFloat(r.amount_eur) AS estimate_amount

WITH c, ef, er,
     declared_amount,
     estimate_amount,

     CASE
         WHEN declared_amount >= 0
          AND estimate_amount > 0
         THEN abs(declared_amount - estimate_amount)
         ELSE null
     END AS absolute_gap

WITH c, ef, er,
     declared_amount,
     estimate_amount,
     absolute_gap,

     CASE
         WHEN absolute_gap IS NOT NULL
         THEN absolute_gap / estimate_amount
         ELSE null
     END AS relative_gap

RETURN
    c.claim_id AS claim_id,
    'R02' AS rule_id,
    'Financial inconsistency' AS rule_name,

    CASE
        WHEN relative_gap IS NULL
          OR ef IS NULL
          OR er IS NULL
            THEN 'unknown'

        WHEN absolute_gap >= $absolute_threshold
         AND relative_gap >= $relative_threshold
            THEN 'triggered'

        ELSE 'not_triggered'
    END AS status,

    declared_amount,
    estimate_amount,
    absolute_gap,

    round(relative_gap * 100, 2) AS relative_gap_pct,

    [id IN [
        ef.evidence_id,
        er.evidence_id
    ] WHERE id IS NOT NULL] AS evidence_ids,

    [ref IN [
        ef.source_ref,
        er.source_ref
    ] WHERE ref IS NOT NULL] AS source_refs;

    // ==================================================
// R03 - Visual inconsistency
// Retrieve declared and observed damage evidence.
// ==================================================

MATCH (c:Claim {claim_id: $claim_id})

OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(ef:Evidence)

WHERE ef.claim_id = c.claim_id
  AND ef.source_type = 'form'
  AND ef.evidence_id = 'ev-form-declared-damage'

WITH c, collect(DISTINCT ef {
    .evidence_id,
    .source_ref,
    .confidence,
    .attributes_json
}) AS declarations

OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(ei:Evidence)
                 -[:DETECTS]->(d:Damage)

WHERE ei.claim_id = c.claim_id
  AND d.claim_id = c.claim_id
  AND ei.source_type = 'image'

RETURN
    c.claim_id AS claim_id,
    'R03' AS rule_id,
    'Visual inconsistency' AS rule_name,

    declarations,

    collect(DISTINCT ei {
        .evidence_id,
        .source_ref,
        .confidence,
        .attributes_json,
        damage_id: d.damage_id,
        class_id: d.class_id,
        damage_type: d.damage_type,
        bounding_box: d.bounding_box,
        mask_area_ratio: d.mask_area_ratio,
        is_mock: d.is_mock
    }) AS detections;

    // R04 - Document contradiction

MATCH (c:Claim {claim_id: $claim_id})

OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(e:Evidence)

WHERE e.claim_id = c.claim_id
  AND e.source_type = 'pdf'

OPTIONAL MATCH (e)-[:SOURCE]->(d:Document)

WHERE d.claim_id = c.claim_id
  AND (c)-[:HAS_DOCUMENT]->(d)

RETURN
    c.claim_id AS claim_id,

    'R04' AS rule_id,

    'Document contradiction' AS rule_name,

    collect(DISTINCT e {
        .evidence_id,
        .source_ref,
        .confidence,
        .attributes_json,

        document_id: d.document_id,
        document_type: d.document_type,
        source_path: d.source_path,
        file_hash: d.file_hash,
        document_is_mock: d.is_mock,
        document_is_synthetic: d.is_synthetic

    }) AS document_evidences;