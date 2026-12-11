# VeriClaim Independent Evaluation Protocol

Version: 1.0
Reference implementation: 884bdcf
Random seed: 42
Status: Pending team approval

## 1. Objectives

Evaluate the technical reliability, contradiction
detection, decision quality, explainability and
computational performance of VeriClaim.

Fraud signals represent material inconsistencies,
not confirmed fraudulent behavior.

## 2. Evaluation Datasets

### Dataset A: Official Development Dataset

- 4 official synthetic claims.
- Original inputs and expected outcomes preserved.
- Used for regression and baseline comparison.
- Not considered an independent holdout dataset.

### Dataset B: Independent Synthetic Dataset

- 60 newly generated claims.
- 173 synthetic PDF documents.
- 233 source files verified using SHA-256.
- 8 scenario groups.
- Deterministic generation with seed 42.

Scenario distribution:

| Scenario | Count |
|---|---:|
| Consistent covered incidents | 10 |
| Excluded mechanical failures | 10 |
| Incomplete evidence | 10 |
| Temporal contradictions | 10 |
| Financial contradictions | 10 |
| Reserved visual scenarios | 4 |
| Document contradictions | 4 |
| Multiple contradictions | 2 |

Raw claims do not contain verified visual evidence.
R03 is therefore expected to remain unknown.

### Dataset C: Controlled Visual Benchmark

- 20 controlled EvidenceStores.
- 40 simulated evidence items.
- 5 consistent visual scenarios.
- 5 visual contradiction scenarios.
- 10 uncertain visual scenarios.

All simulated detections are explicitly marked
as mock and synthetic evidence.

This experiment evaluates R03 decision logic,
not YOLO detection accuracy.

### Dataset D: Controlled Decision Scenarios

- 10 Blind Arbiter test scenarios.
- 5 automatic acceptance cases.
- 4 payment blocking cases.
- 1 human review case.

These tests validate arbitration and approval
of proposed payments.

They do not independently validate the full
contractual payment calculation pipeline.

## 3. Ground Truth and Experimental Isolation

Reference annotations are stored separately
from the evaluated input files.

Ground truth files:

- evaluation/ground_truth/expected.json
- evaluation/ground_truth/expected_reviewed.json
- evaluation/ground_truth/visual_expected.json

Annotations must be reviewed and approved before
benchmark execution.

Predictions must be generated without loading
ground truth into the evaluated components.

Expected rule outcomes and expected business
decisions must not be changed after observing
benchmark predictions.

Any subsequent annotation correction must be
documented and versioned.

## 4. Experimental Modes

### Experiment A: Controlled Rule Evaluation

Evaluate fraud rules using controlled evidence.

Report mock-enabled and mock-disabled modes
separately.

### Experiment B: End-to-End Evaluation

Process the 60 independent synthetic claims
through the integrated pipeline.

Evaluate:

- Form Agent.
- Document Agent.
- EvidenceStore.
- Neo4j Knowledge Graph.
- Fraud Agent.
- Contract Reasoner.
- Consistency Auditor.
- Blind Arbiter.
- Explainability and decision persistence.

The 60 raw claims do not evaluate actual
YOLO inference accuracy.

### Experiment C: Real Vision Evaluation

Report real YOLO results separately using
held-out annotated vehicle images when available.

Do not merge controlled visual results with
real model detection metrics.

### Experiment D: Performance Evaluation

Measure:

- End-to-end latency.
- Cold-start latency.
- Warm-start latency.
- Mean and median latency.
- P95 and P99 latency.
- Processing throughput.
- Peak process memory.
- Execution failure rate.

Record hardware and software configuration.

## 5. Fraud Rule Configuration

R01: 0.30
R02: 0.25
R03: 0.25
R04: 0.20

Financial thresholds:

- Absolute difference: 500 EUR.
- Relative difference: 30 percent.
- Both thresholds must be satisfied.

Visual confidence threshold: 0.75.
Document confidence threshold: 0.75.
Risk review threshold: 0.50.

Correlation discount: 0.20.

No threshold tuning is permitted on the
frozen evaluation dataset.

## 6. Evaluation Metrics

### Contradiction Detection

- Three-class accuracy.
- Precision.
- Recall.
- F1-score.
- False positive rate.
- Unknown rate.
- Assessment coverage.
- Confusion matrices.
- Unsafe triggers on unknown reference cases.

Unknown predictions must not be silently
converted into negative predictions.

Undefined metrics must be reported as null.

### Decision Quality

- Coverage decision accuracy.
- Routing accuracy.
- Fraud risk accuracy.
- Macro F1-score.
- Exact decision match rate.
- Human review rate.
- Fraud review rate.
- Automatic decision rate.
- Approved payment correctness.

### Explainability

- Citation identifier validity.
- Source reference validity.
- Required contractual clause recall.
- Evidence-to-explanation semantic support.

Citation existence alone does not establish
semantic correctness.

### Robustness

- Missing evidence handling.
- Invalid input handling.
- Cross-claim isolation.
- Duplicate attachment detection.
- Document integrity validation.
- Model failure handling.

## 7. Infrastructure Isolation

End-to-end evaluation must use an isolated
Neo4j environment.

Do not delete or modify shared integration
database contents during evaluation.

Record the exact evaluated Git commit,
configuration and dependency versions.

## 8. Reproducibility

Record:

- Dataset version.
- Dataset manifest SHA-256.
- Ground truth SHA-256.
- Evaluation code revision.
- Model checksum.
- Python version.
- Hardware architecture.
- Dependency versions.
- Execution mode.

Preserve raw predictions and aggregate metrics.

## 9. Limitations

All insurance scenarios are synthetic.

Controlled visual evidence does not establish
real-world YOLO accuracy.

The 60 raw claims do not represent automatic
acceptance with fully verified visual evidence.

The generated datasets use limited document
templates and are not representative of the
full diversity of real insurance documents.

The provisional fraud score is rule-based
and is not a calibrated fraud probability.

Reference outcomes derived from implemented
rules assess specification conformance,
not independent real-world predictive validity.

## 10. Reporting

Report each experiment separately.

Include correct cases, false positives,
false negatives, unknown outcomes, technical
failures and documented limitations.

Do not aggregate heterogeneous experiments
into a single misleading accuracy score.
