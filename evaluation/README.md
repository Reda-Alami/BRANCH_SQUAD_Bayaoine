# VeriClaim — Experimental Evaluation

## 1. Objective

Evaluate the complete VeriClaim architecture using a
separate synthetic dataset without modifying the official
competition cases or production modules.

## 2. Dataset

- 60 synthetic insurance claims.
- 173 digital PDF documents.
- 233 source files verified using SHA-256.
- 20 controlled visual contradiction scenarios.
- 4 insurance policies.
- 53 usable repair estimates.

The main dataset contains no vehicle photographs.

## 3. Completed Experiments

| Experiment | Result |
|---|---|
| Evidence Pipeline | 60/60 claims processed |
| Document processing | 170 success, 3 human review |
| Structured evidence | 1794 evidence items |
| Controlled R03 | 40 predictions |
| Mock evidence rejection | 20/20 scenarios abstained |
| Contract Reasoner | 60/60 claims processed |
| Payment formula | 43/43 checks passed |
| Independent contract audit | 300/300 checks passed |
| Pipeline mean latency | 29.497 ms |
| Pipeline P95 latency | 42.407 ms |
| Pipeline throughput | 30.299 claims/sec |
| Peak sampled process RSS | 93.117 MiB |
| Contract reasoning mean latency | 0.098 ms |

These results are component-level measurements, not
end-to-end fraud detection accuracy.

## 4. Offline Validation

The following commands require no Neo4j connection:

    python evaluation/scripts/seed_evaluation_database.py
    python evaluation/scripts/run_end_to_end_benchmark.py
    python evaluation/scripts/evaluate_end_to_end.py

The default execution mode is dry-run.

## 5. Annotation Review

The reference annotations are maintained separately.

Before the official benchmark:

1. Review and approve the reference annotations.
2. Record the actual team approval.
3. Freeze the approved annotation files.
4. Transfer annotation_freeze.json to the benchmark operator.

The prediction runner does not read the reference labels.

Do not approve or modify labels based on observed predictions.

The preliminary R03 predictions were generated before
annotation approval and must be reported accordingly.

## 6. Neo4j Integration — Othmane

Review the evaluation graph initialization scripts before
executing them.

The existing VeriClaim Knowledge Graph architecture must
be reused.

Evaluation-specific files:

    evaluation/cypher/
    evaluation/scripts/prepare_evaluation_graph.py
    evaluation/scripts/seed_evaluation_database.py
    results/evaluation/graph_seed_plan.json

Requirements:

- A separate, dedicated Neo4j instance.
- An empty evaluation database.
- Database name: vericlaim-integration.
- Existing schema constraints applied.
- Correct local .env configuration.
- No concurrent database writers.

Never use the shared application database for this benchmark.

The database name alone does not prove instance isolation.

After reviewing the seed plan and confirming isolation:

    python evaluation/scripts/seed_evaluation_database.py \
        --execute \
        --confirm-isolated-instance

Expected initial graph:

- 60 Claim nodes.
- 60 Incident nodes.
- 4 Policy nodes.
- 53 repair Document nodes.
- 53 RepairEstimate nodes.

The other document and evidence nodes are created
during pipeline execution.

The Neo4j execution paths have not yet been validated
on Reda's machine.

## 7. End-to-End Benchmark — Othmane

After successful graph initialization and actual annotation
approval, place the agreed annotation freeze file at:

    evaluation/ground_truth/annotation_freeze.json

The full reference labels are not required by the runner.

Execute:

    python evaluation/scripts/run_end_to_end_benchmark.py \
        --execute \
        --confirm-isolated-instance \
        --confirm-approved-annotations

The runner reuses VeriClaimOrchestrator in synthetic mode.

It stops on the first processing failure.

Do not silently overwrite results or rerun against
a partially populated evaluation database.

Output directory:

    results/evaluation/end_to_end/

Return the complete directory to Reda, including:

    summary.json
    records.json
    failures.json
    predictions/

## 8. Final Evaluation — Reda

After receiving the complete predictions:

    python evaluation/scripts/evaluate_end_to_end.py \
        --evaluate

The evaluator calculates:

- Coverage decision accuracy.
- Decision routing accuracy.
- Fraud risk classification.
- Per-rule and pooled confusion matrices.
- Precision, recall, F1-score and false positive rate.
- Unknown rates and assessment coverage.
- Financial safety indicators.
- Citation integrity and required clause coverage.
- Manual review rates.
- Scenario-level error analysis.
- End-to-end latency and throughput.

Undefined metrics are reported as null.

## 9. Experimental Limitations

- Synthetic data is not representative of real-world
  insurance fraud prevalence.
- The main dataset contains digital PDFs and no images.
- OCR and YOLO performance are evaluated separately.
- Controlled visual scenarios use simulated evidence.
- Component latency is not end-to-end latency.
- Rule assessment coverage is not classification accuracy.
- Annotation agreement measures specification conformance.
- Developers are familiar with the synthetic scenarios;
  this is not a fully blinded external evaluation.
- The seed plan, database identity and graph relationships
  require review by the graph integration owner.
- SHA-256 checks support reproducibility but do not
  independently authenticate team approval.

## 10. Responsibilities

Reda:

- Evidence extraction and integration adapters.
- Independent benchmarks.
- Evaluation metrics and error analysis.

Othmane:

- Knowledge Graph verification.
- Isolated Neo4j execution.
- Fraud and decision integration verification.
- End-to-end prediction generation.

Joint responsibilities:

- Annotation approval.
- Integrated version selection.
- Final scientific report and demonstration.
