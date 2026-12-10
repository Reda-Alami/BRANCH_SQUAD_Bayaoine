// ============================================
// VeriClaim - Knowledge Graph Schema
// ============================================

// Claim identity
CREATE CONSTRAINT claim_identity IF NOT EXISTS
FOR (c:Claim)
REQUIRE c.claim_id IS UNIQUE;

// Incident identity
CREATE CONSTRAINT incident_identity IF NOT EXISTS
FOR (i:Incident)
REQUIRE (i.claim_id, i.incident_id) IS UNIQUE;

// Evidence identity
CREATE CONSTRAINT evidence_identity IF NOT EXISTS
FOR (e:Evidence)
REQUIRE (e.claim_id, e.evidence_id) IS UNIQUE;

// Document identity
CREATE CONSTRAINT document_identity IF NOT EXISTS
FOR (d:Document)
REQUIRE (d.claim_id, d.document_id) IS UNIQUE;

// Repair estimate identity
CREATE CONSTRAINT estimate_identity IF NOT EXISTS
FOR (r:RepairEstimate)
REQUIRE (r.claim_id, r.estimate_id) IS UNIQUE;

// Damage identity
CREATE CONSTRAINT damage_identity IF NOT EXISTS
FOR (d:Damage)
REQUIRE (d.claim_id, d.damage_id) IS UNIQUE;

// Policy identity
CREATE CONSTRAINT policy_identity IF NOT EXISTS
FOR (p:Policy)
REQUIRE p.policy_id IS UNIQUE;

// Fraud signal identity
CREATE CONSTRAINT fraud_signal_identity IF NOT EXISTS
FOR (f:FraudSignal)
REQUIRE (f.claim_id, f.signal_id) IS UNIQUE;

// Clause identity
CREATE CONSTRAINT clause_identity IF NOT EXISTS
FOR (c:Clause)
REQUIRE (c.source_ref, c.clause_id) IS UNIQUE;

// Vehicle identity
CREATE CONSTRAINT vehicle_identity IF NOT EXISTS
FOR (v:Vehicle)
REQUIRE v.vehicle_id IS UNIQUE;

// Decision identity
CREATE CONSTRAINT decision_identity IF NOT EXISTS
FOR (d:Decision)
REQUIRE (d.claim_id, d.decision_id) IS UNIQUE;


// ============================================
// Query Performance Indexes
// ============================================

CREATE INDEX incident_date_index IF NOT EXISTS
FOR (i:Incident)
ON (i.date);

CREATE INDEX evidence_source_type_index IF NOT EXISTS
FOR (e:Evidence)
ON (e.source_type);

CREATE INDEX document_hash_index IF NOT EXISTS
FOR (d:Document)
ON (d.file_hash);

CREATE INDEX fraud_rule_index IF NOT EXISTS
FOR (f:FraudSignal)
ON (f.rule_id);

CREATE INDEX damage_type_index IF NOT EXISTS
FOR (d:Damage)
ON (d.damage_type);

CREATE INDEX estimate_date_index IF NOT EXISTS
FOR (r:RepairEstimate)
ON (r.date);

// YOLO damage class index
CREATE INDEX damage_class_id_index IF NOT EXISTS
FOR (d:Damage)
ON (d.class_id);