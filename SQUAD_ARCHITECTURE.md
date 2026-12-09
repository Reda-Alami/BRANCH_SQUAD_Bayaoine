# VeriClaim — Squad Bayaoine
## Knowledge Graph-Enhanced Explainable AI for Automobile Insurance Claims

**Version:** 0.1 — architecture and development plan; implementation and evaluation pending.

| Team member | Primary responsibility |
|---|---|
| Reda El Alami Idrissi | Computer Vision and Deep Learning (Google Colab) |
| Othmane Baddir | Knowledge Graph and Explainable AI (Neo4j Desktop) |

**Repository:** `Reda-Alami/BRANCH_SQUAD_Bayaoine`  
**Integration branch:** `BRANCH_SQUAD_Bayaoine`

This document supplements the organizer's [reference architecture](ARCHITECTURE.md). The original starter files and `main` branch are preserved.

## 1. Objective

Develop a reproducible prototype that validates automobile claim files, analyzes multiple modalities, extracts structured evidence, retrieves applicable insurance clauses, identifies potential fraud indicators and recommends coverage, non-coverage or human review with traceable explanations. The prototype is decision support, not a real insurance determination; a fraud-risk score is not proof of fraud.

Deliver a complete intermediate system first, then add advanced features where feasible: parallel specialist execution, human-review portal and evaluation dashboard. The main contribution is Knowledge Graph-enhanced explainability.

## 2. End-to-end architecture

```mermaid
flowchart TD
    A[Claim form, photos, documents and policy] --> B[Validation and classification]
    B --> C[Deterministic Python orchestrator]
    C --> V[Vision agent: YOLO]
    C --> D[Document agent: text, PDF, OCR]
    C --> F[Form agent: JSON]
    V --> E[Validated EvidenceStore]
    D --> E
    F --> E
    E --> R[Contract reasoner: retrieval and coverage rules]
    E --> G[Neo4j graph builder]
    G --> H[Cypher reasoning and fraud indicators]
    H --> X[Explainable scoring and graph paths]
    R --> S[Enriched EvidenceStore]
    X --> S
    E --> S
    S --> U[Consistency and citation auditor]
    U --> J[Blind arbiter]
    J --> K[Covered / Not covered / Human review]
    K --> L[Streamlit dashboard, audit trail and draft letter]
```

The orchestrator is deterministic Python code and controls ordering, retries, error states and validation. Only specialist agents read their designated original files. The arbiter receives only a validated EvidenceStore snapshot: no raw documents, images, policies, direct Neo4j queries or direct external model calls. Contract and fraud findings are recorded with evidence identifiers before arbitration.

## 3. Development environments and integration

```mermaid
flowchart LR
    A[Reda: Google Colab] --> B[VehiDE preparation and YOLO training]
    B --> C[Vision inference code and trained weights]
    D[Othmane: Neo4j Desktop] --> E[Graph schema, Cypher, fraud and XAI code]
    C -->|Code and notebook| F[Shared GitHub squad branch]
    E --> F
    F --> G[Local Python application]
    C -.->|Authorized weights transferred separately| G
    G --> H[Local Neo4j via Python driver]
    G --> I[Streamlit demonstration]
```

- Colab is a training environment, not a dependency of the final application. Free GPU resources are not guaranteed; save checkpoints outside ephemeral sessions.
- Neo4j Desktop is Othmane's local development environment. Recreate the graph from schema, import scripts and synthetic data instead of committing a database dump.
- Final demonstration: preferably on Othmane's computer, with local Neo4j, Python, compatible CPU inference runtime and downloaded vision weights. No active Colab session needed.
- Hosted Colab cannot directly access another computer's `localhost`. No public Neo4j port exposure is needed.
- GitHub shares source code, notebooks, contracts, tests and small non-sensitive results. Large datasets and checkpoints stay outside Git; document authorized artifact download/transfer, versions and checksums.

## 4. Responsibilities

| Owner | Work | Deliverables |
|---|---|---|
| Reda | VehiDE inspection, annotation conversion, training/validation/test preparation, YOLO transfer learning and evaluation, inference | Training notebook, metrics, model export instructions, `vision_agent.py`, validated visual evidence |
| Othmane | Graph schema, constraints, evidence ingestion, Cypher reasoning, fraud risk scoring, graph paths | Cypher scripts, Neo4j client, graph builder, fraud agent, explanations and tests |
| Both | Core integration, form and document extraction, contract retrieval, orchestration, arbitration, dashboard and evaluation | EvidenceStore validation, shared interfaces, integration tests, README and final PDF report |

Othmane can develop independently with organizer synthetic claims and explicitly labelled mock visual evidence. Replace mock outputs with genuine inference at integration; never report fixtures as model predictions.

## 5. Planned repository structure

Existing organizer files remain unchanged until a coordinated update is needed. The following are planned additions, not completed implementation.

```text
BRANCH_SQUAD_Bayaoine/
├── ARCHITECTURE.md               # organizer reference
├── SQUAD_ARCHITECTURE.md          # this document
├── contracts/
│   └── evidence-store.schema.json
├── data/
│   ├── sample-claim/
│   ├── synthetic-dataset/
│   └── vehide/                   # instructions only in Git
├── notebooks/
│   └── train_vision.ipynb        # Reda
├── models/
│   └── vision/                   # local weights; instructions/checksum in Git
├── src/
│   ├── vision/
│   │   └── vision_agent.py       # Reda
│   ├── graph/                    # Othmane
│   │   ├── neo4j_client.py
│   │   ├── graph_builder.py
│   │   ├── schema.cypher
│   │   ├── seed.cypher
│   │   └── fraud_queries.cypher
│   ├── fraud/                    # Othmane
│   │   ├── fraud_agent.py
│   │   └── explanation.py
│   ├── documents/                # shared
│   ├── contract/                 # shared
│   └── core/                     # shared
│       ├── evidence_store.py
│       ├── orchestrator.py
│       └── arbiter.py
├── tests/
├── results/
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 6. Shared interface: EvidenceStore

The organizer's [JSON Schema](contracts/evidence-store.schema.json) is authoritative. Preserve compatibility. The top-level object includes `claim_id`, `domain` (`auto`), `evidences`, `fraud` (score and string signals), and `consistency` (status and string issues). Every evidence item has an `evidence_id`, `source_type`, `claim` and `confidence`. Include `source_ref` and `attributes` for provenance. Evidence IDs must be unique per claim and graph nodes use a composite claim/evidence identity.

### 6.1 Illustrative visual evidence (mock, not measured)

```json
{
  "evidence_id": "ev-image-damage-001",
  "source_type": "image",
  "source_ref": "damage_photo.jpg",
  "claim": "A dent is detected",
  "confidence": 0.94,
  "attributes": {
    "damage_type": "dent",
    "vehicle_part": null,
    "model_version": "example-only",
    "is_mock": true
  }
}
```

The actual damage classes depend on VehiDE annotations. Only populate vehicle part, severity or location if reliably supported by the model or another validated extractor. Unknown values remain null or omitted, never fabricated. Optional geometry documents coordinate convention and image dimensions. Detection confidence is not a fraud probability.

### 6.2 Proposed Python module boundaries

```python
# Design signatures, not yet implemented.
analyze_image(image_path, claim_id) -> list[Evidence]
extract_form(form_path, claim_id) -> list[Evidence]
extract_document(document_path, claim_id) -> list[Evidence]
build_graph(evidence_store) -> None
evaluate_fraud(evidence_store) -> FraudAssessment
retrieve_clauses(evidence_store, policy_source) -> list[Evidence]
audit(evidence_store) -> EvidenceStore
decide(validated_evidence_store) -> Decision
```

FraudAssessment is an internal object containing score, rule IDs, risk contributions, supporting evidence IDs, explanations, graph paths and unknown checks. Map score and signal strings to the organizer's fraud object; retain detailed provenance in schema-compatible evidence attributes or a documented extension. Reject invalid citations. Keep mock evidence labelled and exclude it from genuine inference claims. Coordinate interface changes together.

## 7. Knowledge Graph and explainable fraud risk

```mermaid
flowchart LR
    C[Claim] -->|SUPPORTED_BY| E[Evidence]
    E -->|DESCRIBES| D[Damage or repair estimate]
    C -->|UNDER_POLICY| P[Policy]
    P -->|CONTAINS| K[Clause]
    C -->|HAS_SIGNAL| S[FraudSignal]
    S -->|SUPPORTED_BY| E
```

Initial entities: Claim, Vehicle (when identifiable), Policy, Incident, Document, Damage, RepairEstimate, Evidence, FraudSignal, Clause and Decision. Proposed relationships include `INVOLVES`, `UNDER_POLICY`, `REPORTS`, `SUPPORTED_BY`, `DETECTS`, `CONTAINS`, `HAS_SIGNAL` and `ASSESSED_BY`. Retain provenance for every fact and derived relation; scope queries to the relevant claim and authorized history.

| Proposed rule | Required supporting evidence |
|---|---|
| Estimate predates incident | Extracted estimate and incident dates |
| Material amount discrepancy | Comparable amounts and currencies |
| Contradictory document facts | Verified corresponding attributes |
| Visual damage inconsistent with declaration | Reliable location/part evidence and adequate image coverage |
| Reused document or image | Reliable hashes and distinct claims; exclude shared fixture assets |
| Abnormally frequent claims | Reliable vehicle identifiers and authorized history |

Start with interpretable weighted rules: `score = min(1, sum(weight_i * signal_i))`, with normalized nonnegative contributions. Weights and review thresholds are development parameters, not calibrated probabilities. Missing information is uncertainty, not fraud; track evaluated versus unknown checks. Avoid double-counting correlated signals. Material contradictions, ambiguity and insufficient confidence trigger human review. Fraud flags do not automatically deny coverage.

Each signal should carry rule ID, contribution, supporting evidence IDs, a human-readable explanation and a graph path when applicable. The official synthetic cases reuse attachments; this must not automatically trigger duplicate fraud rules.

### 7.1 XAI methods from our presentation

- **Path-based explanation (core):** show actual graph facts and traversal paths used by reasoning rules.
- **Neuro-symbolic AI (core):** combine learned vision predictions with explicit contract and fraud rules.
- **SHAP + Knowledge Graph (optional):** train a suitable supervised fraud model (e.g. XGBoost) only if relevant labels and compatible inference features exist. Explain actual predictions with SHAP and connect contributions to evidence.
- **GraphRAG (optional):** retrieve connected facts and clauses for grounded explanation; generated text must never override validated evidence or deterministic controls.

## 8. Contract reasoning, decisions and errors

Retrieve relevant clauses through a reproducible lexical baseline, with optional sentence embeddings/FAISS and grounded generation. Apply explicit policy dates, coverage, exclusions and deductible checks. Record clause and evidence identifiers before arbitration.

Decisions: `covered`, `not_covered`, `undetermined`, with separate routes `automatic`, `human_review`, `fraud_review`. Return claim ID, route, decision, score, supporting citations, explanation, confidence with defined semantics and eligible amount where applicable.

Handle organizer states `invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, `needs_human_review`. Reject malformed evidence and unsupported citations; preserve diagnostics. Missing required evidence or unresolved contradictions must not produce automatic approval. Test the arbiter with raw files and Neo4j unavailable.

## 9. Datasets and experimental protocol

| Dataset | Purpose |
|---|---|
| [VehiDE](data/vehide/README.md) | Train and evaluate vehicle damage detection/segmentation. Inspect actual annotations before model selection. |
| [Organizer synthetic cases](data/synthetic-dataset/README.md) and sample claim | Functional development and mandatory end-to-end cases. SVG drawings are not real photos; use a labelled synthetic adapter or abstain. |
| Additional held-out synthetic claims | Independent evaluation, perturbation tests, false positives/negatives. Separate from tuning. |
| Optional public labelled fraud dataset | Separate supervised ML experiment if licensing and compatible features allow. Do not falsely join unrelated records to VehiDE. |

Mandatory cases (expected outcomes, not measured results):

| Case | Expected outcome | Clauses |
|---|---|---|
| CLM-SYN-001 | Covered, automatic, low risk, deductible applied | C-01, C-05 |
| CLM-SYN-002 | Undetermined, human review, missing evidence | C-03 |
| CLM-SYN-003 | Undetermined, fraud review, material contradictions | C-01, C-04 |
| CLM-SYN-004 | Not covered, automatic, low risk | C-02 |

| Component | Metrics |
|---|---|
| Vision | Precision, recall, mAP@50, mAP@50–95 (box/mask as applicable), inference time |
| Extraction | Exact match and field-level precision/recall/F1 |
| Contract retrieval | Recall@K, correct clauses |
| Fraud | Precision, recall, F1, PR-AUC/confusion matrix when reliable labels exist; rule correctness and false positives |
| XAI | Citation existence, evidential support, graph-path correctness |
| Decision | Accuracy, routing accuracy, human-review rate |
| System | Mean and p95 latency, failure rate by agent, estimated cost |

Test missing/corrupted attachments, contradictory dates and invalid citations. Four visible development cases do not establish real-world generalization. Record actual results only. The final PDF will include team members, architecture, dataset sources, models, changes, protocol, correct and incorrect examples, fraud/decision performance, latency, cost, limitations and future improvements.

## 10. Technology stack and security

| Layer | Proposed tools |
|---|---|
| Vision | PyTorch, YOLO, OpenCV, Google Colab |
| Graph | Neo4j Desktop, Cypher, official Python driver |
| Validation and orchestration | Python, Pydantic/JSON Schema |
| Documents | Text parsing, PyMuPDF, OCR when necessary |
| Contract | Lexical retrieval and rules; optional embeddings/FAISS |
| Optional fraud ML and XAI | scikit-learn, XGBoost, SHAP |
| Demo and tests | Streamlit, optional FastAPI, pytest |
| Collaboration | Git and GitHub |

Pin compatible dependencies after environment checks. Example local configuration (placeholders only):

```dotenv
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=<local-secret>
VISION_MODEL_PATH=models/vision/best.pt
```

Use local `.env` and verify `.gitignore`. Never commit secrets, Kaggle tokens, real personal data, downloaded datasets or unauthorized weights. Review dataset and model licenses, document reproducible downloads and checksums.

## 11. Parallel development and Git workflow

The squad branch is the shared integration target. Recommended independent feature branches: `feature/reda-vision` and `feature/othmane-graph-xai`, both based on the latest squad branch. Pull requests must target the squad branch, not `main`. If the team chooses direct shared-branch pushes instead, pull/rebase before starting and before pushing, stage only owned files, and never force-push the shared branch.

1. Both synchronize the architecture and agree on shared interfaces.
2. Reda inspects VehiDE and prepares Colab; Othmane creates the graph using synthetic evidence.
3. Develop and test modules independently, following the shared EvidenceStore format.
4. Integrate actual vision output into Neo4j; add shared form/document and contract agents.
5. Integrate deterministic orchestration, auditor, blind arbiter and Streamlit.
6. Execute mandatory cases, held-out tests and perturbations; measure performance.
7. Finalize README, source code and PDF report; submit the squad branch.

## References

- [Organizer README](README.md), [brief](BRIEF.md), [reference architecture](ARCHITECTURE.md)
- [EvidenceStore schema](contracts/evidence-store.schema.json)
- [Datasets](DATASETS.md), [synthetic cases](data/synthetic-dataset/README.md), [VehiDE](data/vehide/README.md)
- [Evaluator guide](EVALUATOR_GUIDE.md), [results expectations](RESULTS_EXPECTATIONS.md), [evaluation](EVALUATION.md), [submission](SUBMISSION.md)
