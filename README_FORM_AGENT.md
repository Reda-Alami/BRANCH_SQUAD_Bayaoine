# VeriClaim — Form Agent

## 1. Overview

The Form Agent is a deterministic component of the VeriClaim
multi-agent insurance claim analysis system.

It processes structured claim declarations, normalizes heterogeneous
JSON formats, validates business fields, detects internal
inconsistencies, and generates evidence compatible with the
official VeriClaim EvidenceStore JSON Schema.

Author: Reda El Alami Idrissi

Project: VeriClaim — HackShield 2026

## 2. Objectives

- Support existing VeriClaim claim declaration formats.
- Normalize heterogeneous JSON structures.
- Preserve source provenance.
- Validate claim and policy identifiers.
- Validate dates and financial amounts.
- Identify missing and invalid information.
- Detect contradictory declarations.
- Normalize attachment metadata.
- Generate structured and traceable evidence.
- Support integration with Neo4j and the Fraud Agent.
- Route incomplete or invalid declarations to human review.

## 3. Architecture

```mermaid
flowchart TD
    A[Raw Claim JSON] --> B[Form Normalizer]
    B --> C[Form Validator]
    C --> D[Form Evidence Builder]
    D --> E[JSON Schema Validation]
    E --> F[Form Agent Output]
    F --> G[Multi-Agent Orchestrator]
    G --> H[EvidenceStore]
    H --> I[Knowledge Graph and Fraud Agent]
```

The Form Agent does not calculate fraud scores or make
insurance coverage decisions.

These responsibilities belong to downstream components.

## 4. Project Structure

```text
agents/
    form_normalizer.py
    form_validator.py
    form_evidence_builder.py
    form_agent.py

contracts/
    evidence-store.schema.json

scripts/
    test_form_agent.py
    test_form_robustness.py
    benchmark_form_agent.py

results/form/
    evidence_builder_results.json
    form_agent_integration_results.json
    form_robustness_results.json
    form_benchmark_metrics.json

README_FORM_AGENT.md
requirements-form.txt
```

## 5. Components

### 5.1 Form Normalizer

Supports the two existing claim formats:

- Nested demonstration claim.
- Flat synthetic dataset claims.

Responsibilities:

- Field normalization.
- JSON source pointer preservation.
- Conflicting field detection.
- Attachment metadata normalization.
- Explicit versus inferred domain distinction.
- Preservation of the original input.

### 5.2 Form Validator

Responsibilities:

- Claim and policy identifier format validation.
- Automobile domain validation.
- ISO date validation.
- Timestamp validation.
- Financial amount validation.
- Incident type validation.
- Missing field detection.
- Internal temporal consistency checks.
- Duplicate attachment detection.

Financial amounts must be finite, numeric and non-negative.

Invalid fields are excluded from evidence generation.

An invalid claim identity prevents all evidence generation.

### 5.3 Form Evidence Builder

Generates structured evidence using the official
EvidenceStore schema.

Evidence includes:

- Evidence identifier.
- Source type.
- Source reference.
- Human-readable claim.
- Confidence score.
- Structured attributes.
- Source provenance.
- Validation status.
- Verification status.
- Synthetic data indicator.
- Human review indicator.

A confidence value of 1.0 represents extraction certainty,
not the factual truth of a policyholder declaration.

### 5.4 Form Agent

The Form Agent combines normalization, validation and
evidence generation into a single reusable interface.

It also handles processing errors and measures execution time.

## 6. Installation

The component was tested using Python 3.11.14.

Install the required dependencies:

```bash
python -m pip install -r requirements-form.txt
```

No GPU, external API, machine learning model or database
connection is required for standalone processing.

The jsonschema dependency is required for evidence validation.
The psutil dependency is used for performance benchmarking.

## 7. Usage

```python
import json

from agents.form_agent import FormAgent

with open(
    "data/sample-claim/claim.json",
    encoding="utf-8"
) as f:
    claim = json.load(f)

agent = FormAgent()

result = agent.process(
    claim_data=claim,
    source_ref="data/sample-claim/claim.json",
    is_synthetic=True
)

print(json.dumps(result, indent=4))
```

The FormAgent instance should preferably be reused across
requests rather than initialized for every claim.

## 8. Output Contract

The agent returns:

- agent
- claim_id
- domain
- status
- identity_valid
- normalized_claim
- provenance
- domain_inferred
- evidences
- validation
- consistency
- errors
- processing_time_seconds

Supported processing statuses:

- success
- needs_human_review

Supported consistency statuses:

- consistent
- ambiguous
- inconsistent

The normalized_claim output contains validated fields.

Attachment entries represent normalized metadata and must
not be treated as authorized filesystem paths.

A successful form processing status does not imply that
the claim is covered or free from fraud.

## 9. Knowledge Graph Compatibility

The following evidence identifiers are compatible with
the existing Neo4j business facts mapping.

| Evidence ID | Attribute |
|---|---|
| ev-form-incident-date | incident_date |
| ev-form-incident-type | incident_type |
| ev-form-declared-amount | amount_eur |

Additional evidence is generated for other explicitly
declared and validated fields.

Fixed evidence identifiers are scoped to a claim.
The graph integration must maintain claim-level isolation.

### Example Evidence

```json
{
    "evidence_id": "ev-form-declared-amount",
    "source_type": "form",
    "source_ref": "data/synthetic-dataset/claims.json#/0/estimated_amount_eur",
    "claim": "Declared repair amount in EUR: 1850",
    "confidence": 1.0,
    "attributes": {
        "amount_eur": 1850,
        "field": "estimated_amount_eur",
        "value": 1850,
        "validation_status": "valid",
        "verification_status": "self_reported",
        "confidence_kind": "extraction_certainty",
        "is_synthetic": true,
        "source_pointers": [
            "/estimated_amount_eur"
        ],
        "form_review_required": false
    }
}
```

The Form Agent must not interpret policyholder-declared
coverage or deductible information as independently
verified contractual facts.

## 10. Validation Protocol

The component was evaluated using:

- One official demonstration claim.
- Four synthetic insurance claims.
- Twenty-five robustness scenarios.
- Repeated CPU performance measurements.

### 10.1 Functional Tests

| Component | Passed |
|---|---:|
| Form Normalizer | 5/5 |
| Form Validator | 5/5 |
| Form Evidence Builder | 5/5 |
| Form Agent Integration | 5/5 |
| Robustness Tests | 25/25 |
| Total cumulative checks | 45/45 |

These checks reuse some of the same input declarations.
They do not represent 45 independent insurance claims.

### 10.2 Official Claim Results

| Claim | Evidence Count | Status |
|---|---:|---|
| CLM-DEMO-001 | 9 | needs_human_review |
| CLM-SYN-001 | 6 | success |
| CLM-SYN-002 | 6 | success |
| CLM-SYN-003 | 6 | success |
| CLM-SYN-004 | 6 | success |

Total structured evidence: 33.

All five temporary EvidenceStores passed schema validation.

Evidence generation was deterministic across repeated
executions using identical inputs.

The demonstration claim requires review because the
incident type is missing.

### 10.3 Robustness Tests

| Category | Passed |
|---|---:|
| Input structure | 3/3 |
| Identity and domain | 5/5 |
| Dates | 4/4 |
| Financial fields | 5/5 |
| Business fields | 3/3 |
| Attachments | 3/3 |
| Contradictory fields | 2/2 |
| Total | 25/25 |

All tested problematic declarations were routed to
human review.

All nine invalid-input or invalid-identity scenarios
produced zero evidence.

Invalid individual fields were excluded while preserving
other validated observations.

## 11. CPU Performance Benchmark

### 11.1 Environment

- Python 3.11.14
- macOS Monterey 12.7.6
- Intel x86_64 architecture
- Four logical CPU cores
- CPU-only execution

### 11.2 Protocol

- Five distinct claims.
- 200 repetitions per claim.
- Ten warm-up iterations.
- 1,000 measured processing operations.
- Sequential execution.
- Reused FormAgent instance.
- Input declarations preloaded into memory.

### 11.3 Results

| Metric | Result |
|---|---:|
| Processing operations | 1000 |
| Unexpected errors | 0 |
| Successful statuses | 800 |
| Human review statuses | 200 |
| Total generated evidence instances | 6600 |
| Mean latency | 1.178 ms |
| Median latency | 1.011 ms |
| Standard deviation | 0.822 ms |
| Minimum latency | 0.606 ms |
| Maximum latency | 16.510 ms |
| P95 latency | 2.294 ms |
| P99 latency | 3.604 ms |
| Throughput | 817.70 operations/s |
| Total benchmark duration | 1.223 s |
| Mean sampled process RSS | 40.018 MiB |
| Maximum sampled process RSS | 40.723 MiB |

### 11.4 Per-Claim Performance

| Claim | Mean latency | P95 latency |
|---|---:|---:|
| CLM-DEMO-001 | 1.568 ms | 3.072 ms |
| CLM-SYN-001 | 1.081 ms | 1.928 ms |
| CLM-SYN-002 | 1.055 ms | 2.051 ms |
| CLM-SYN-003 | 1.169 ms | 2.019 ms |
| CLM-SYN-004 | 1.015 ms | 1.849 ms |

### 11.5 Interpretation

The 200 review statuses correspond to repeated processing
of the demonstration claim with a missing incident type.

The 6600 evidence instances include repeated outputs
from the same five declarations.

Memory measurements represent sampled Python process RSS,
not isolated model memory or a guaranteed peak.

These measurements exclude API calls, database writes,
attachment processing and end-to-end orchestration.

## 12. Reproduce the Results

From the repository root:

```bash
python scripts/test_form_agent.py
python scripts/test_form_robustness.py
python scripts/benchmark_form_agent.py
```

Results are saved under:

```text
results/form/
```

Performance measurements may vary depending on hardware,
system load and Python environment.

## 13. Error Handling

The Form Agent supports:

- Invalid JSON object structures.
- Missing claim identifiers.
- Invalid policy identifiers.
- Unsupported domains.
- Impossible dates.
- Invalid financial amounts.
- Conflicting field values.
- Unsupported attachment metadata.
- Unexpected processing exceptions.

Problematic inputs are routed to human review.

No evidence is generated for an invalid claim identity.

## 14. Integration Requirements

The multi-agent orchestrator must:

1. Validate the returned claim identity.
2. Preserve form evidence and provenance.
3. Resolve attachment paths securely before opening files.
4. Enforce permitted directories and file size limits.
5. Distinguish synthetic fixtures from real inputs.
6. Aggregate evidence from other agents.
7. Validate the complete EvidenceStore.
8. Preserve missing and contradictory field diagnostics.
9. Calculate fraud risk using the dedicated Fraud Agent.
10. Obtain coverage decisions from the Contract Reasoner
    and final decision component.

The Form Agent does not independently authenticate the
policyholder or verify policy ownership.

Standalone tests verify compatibility with expected
business fact identifiers and attributes. Actual Neo4j
writes require additional integration testing.

### 14.1 Orchestrator Interface

```python
from agents.form_agent import FormAgent

form_agent = FormAgent()

form_result = form_agent.process(
    claim_data=claim_data,
    source_ref="claim.json",
    is_synthetic=False
)

if form_result["identity_valid"] and not form_result["errors"]:

    normalized_claim = form_result["normalized_claim"]

    form_evidences = form_result["evidences"]

    form_consistency = form_result["consistency"]

    form_status = form_result["status"]

else:

    # Stop automatic processing and route to human review.
    pass
```

The orchestrator must preserve the human review status
and must not treat partial evidence as a complete claim.

The fraud score and final consistency assessment are
owned by the orchestrator and downstream agents.

## 15. Limitations

- Evaluation uses a small synthetic claim collection.
- Repeated benchmark operations do not measure generalization.
- Incident categories are based on a provisional vocabulary.
- A missing domain defaults to the automobile project context.
- Missing declaration timestamps are accepted for compatibility
  with the current synthetic dataset.
- Attachment metadata is normalized but files are not opened.
- Attachment path confinement is not implemented in this agent.
- Syntactically valid identifiers do not prove ownership.
- Declared information is not independently verified.
- Internal temporal contradictions are preserved as
  observations and flagged for review.
- No fraud probability or coverage decision is produced.
- Schema validity does not guarantee factual correctness.
- End-to-end integration with Neo4j remains to be validated.
- Robustness tests are not a comprehensive security audit.

## 16. Future Improvements

- Introduce versioned claim input schemas.
- Harmonize incident types with the contract taxonomy.
- Extend validation to more diverse insurance declarations.
- Add resource limits for excessively large requests.
- Strengthen attachment authorization at the orchestration layer.
- Evaluate the component on independent synthetic scenarios.
- Integrate with the complete VeriClaim multi-agent pipeline.

## 17. Conclusion

The Form Agent provides a lightweight, deterministic and
traceable entry point for structured insurance claim data.

It supports normalization, validation, evidence generation
and human review routing without requiring a GPU or
external inference service.

The component is ready for controlled integration with
the remaining VeriClaim agents.
