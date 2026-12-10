# VeriClaim — Document Agent

## 1. Overview

The VeriClaim Document Agent is a CPU-based document
processing pipeline developed for HackShield 2026.

It extracts structured insurance information from digital
PDFs, scanned PDFs and the official synthetic TXT repair
estimate.

The agent provides traceable evidence to the central
EvidenceStore for downstream contract reasoning, consistency
analysis and explainable fraud-risk assessment.

It does not independently determine insurance coverage,
document authenticity or fraud.

## 2. Objectives

- Extract text from digital and scanned PDF documents.
- Identify insurance document types.
- Extract structured business information.
- Detect missing, invalid and contradictory fields.
- Verify document identifiers against claim context.
- Generate traceable and schema-compliant evidence.
- Refer uncertain or invalid documents for human review.
- Support the official synthetic repair estimate.
- Operate locally without paid external APIs.

## 3. Architecture

```mermaid
flowchart TD
    A[Document Input and Claim Context] --> B[Format Router]

    B --> C[PDF Extractor]
    B --> D[TXT Extractor]

    C --> E{OCR Required?}

    E -->|No| F[Digital Text]
    E -->|Yes| G[Tesseract OCR]

    F --> H[Document Classifier]
    G --> H

    H --> I[Information Extractor]
    I --> J[Semantic Validation]
    J --> K[Evidence Builder]

    D --> L[Text Evidence Adapter]
    L --> M[Attachment Verification]

    K --> N[Document Evidence and Issues]
    M --> N

    N --> O[Central Orchestrator]
    O --> P[EvidenceStore]
```

## 4. Technology Stack

| Technology | Version | Purpose |
|---|---|---|
| Python | 3.11.14 | Runtime |
| PyMuPDF | 1.26.1 | PDF parsing |
| Tesseract | 5.5.5 | OCR engine |
| pytesseract | 0.3.13 | OCR interface |
| Pillow | 13.0.0 | Image preprocessing |
| ReportLab | 5.1.3 | Synthetic PDF generation |
| jsonschema | 4.26.0 | Evidence validation |
| pytest | 9.2.0 | Testing utilities |
| SHA-256 | Standard library | Document fingerprinting |
| Regex | Standard library | Information extraction |

The document pipeline uses deterministic rule-based NLP
rather than a trained language model.

No GPU or external LLM API is required.

## 5. Project Structure

    agents/
        pdf_extractor.py
        ocr_engine.py
        document_classifier.py
        information_extractor.py
        evidence_builder.py
        text_document_extractor.py
        text_evidence_adapter.py
        document_agent.py

    scripts/
        generate_synthetic_documents.py
        generate_scanned_documents.py
        evaluate_pdf_extractor.py
        evaluate_ocr_engine.py
        evaluate_document_classifier.py
        evaluate_information_extractor.py
        evaluate_document_agent.py
        test_document_agent.py
        test_evidence_builder.py
        test_official_document_cases.py
        test_document_robustness.py

    data/documents/
        synthetic/
            digital/
            scanned/
        ground_truth/

    results/document/
        baseline/
        *_metrics.json
        *_results.json
        *_errors.json

    contracts/
        evidence-store.schema.json

## 6. Installation

Run all commands from the repository root.

### Python environment

    python3.11 -m venv .venv
    source .venv/bin/activate

    python -m pip install -r requirements-document.txt

    python -m pip check

### Tesseract on macOS

For supported Homebrew installations:

    brew install tesseract

### Tesseract on Ubuntu or Debian

    sudo apt update
    sudo apt install tesseract-ocr tesseract-ocr-eng

### Alternative installation with Micromamba

If Micromamba is already installed:

    micromamba create -y \
      -p "$HOME/.vericlaim-ocr" \
      -c conda-forge \
      tesseract=5.5.5

    export TESSERACT_CMD="$HOME/.vericlaim-ocr/bin/tesseract"

This alternative was used successfully on macOS Monterey
with an Intel processor.

### Verify OCR installation

For a standard system installation:

    tesseract --version
    tesseract --list-langs

For a custom installation:

    "$TESSERACT_CMD" --version
    "$TESSERACT_CMD" --list-langs

The default OCR language is English (eng).

The exact system package versions may differ across
operating systems.

## 7. Supported Document Types

- Repair estimate
- Accident statement
- Accident report
- Insurance policy

Unsupported document types are referred for human review.

The current implementation supports single-page PDFs.
Multipage documents are detected and referred for review
rather than assigned incorrect page references.

TXT support is limited to the official synthetic repair
estimate format.

## 8. Dataset

The benchmark contains 90 synthetic PDFs:

- 45 digital PDF documents.
- 45 scanned variants of the same documents.

Digital document distribution:

| Document category | Count |
|---|---:|
| Normal repair estimates | 10 |
| Accident statements | 10 |
| Accident reports | 10 |
| Insurance policies | 5 |
| Incomplete repair estimates | 5 |
| Contradictory repair estimates | 5 |
| Total | 45 |

Scanned documents are divided into three quality levels:

| Scan quality | Count |
|---|---:|
| High | 15 |
| Medium | 15 |
| Low | 15 |

The dataset is synthetic and does not contain real insurance
customer records.

Ground-truth annotations are stored separately and are used
for evaluation. Expected claim and policy identifiers are
provided as test context.

Ground-truth values are not used to correct extracted fields
during inference.

### Dataset regeneration

The generated benchmark is included in the repository.

To regenerate it:

    python -m scripts.generate_synthetic_documents
    python -m scripts.generate_scanned_documents

## 9. Information Extraction

The pipeline extracts business fields such as:

- Document ID
- Claim ID
- Policy ID
- Incident date and type
- Incident description
- Repair amount and currency
- Declared amount
- Insurance product
- Policy validity dates
- Deductible
- Insurance coverage

Extraction uses regular expressions, field normalization
and deterministic semantic validation.

The second extraction version adds controlled business
vocabularies for incident types, insurance products and
coverage types.

Invalid identifiers are not automatically corrected using
approximate string matching.

## 10. EvidenceStore Integration

Example usage:

```python
from agents.document_agent import DocumentAgent

agent = DocumentAgent()

result = agent.process(
    file_path=(
        "data/documents/synthetic/digital/"
        "doc-repair_estimate-001-normal.pdf"
    ),
    expected_claim_id=(
        "CLM-DOC-REPAIR_ESTIMATE-001-NORMAL"
    ),
    expected_policy_id=(
        "POL-DOC-REPAIR_ESTIMATE-001-NORMAL"
    )
)

print(result["status"])
print(result["evidences"])
print(result["consistency"])
```

Each evidence contains:

- Unique deterministic evidence ID.
- Source type.
- Verifiable source reference.
- Human-readable assertion.
- Heuristic confidence score.
- Structured attributes.
- SHA-256 document fingerprint.
- Extraction method.
- Raw extracted value, when available.

Individual evidence objects are validated against:

    contracts/evidence-store.schema.json

The Document Agent returns evidence and consistency issues.

The central Orchestrator is responsible for constructing
and validating the complete EvidenceStore, including
fraud signals and global consistency.

### Confidence

Digital extraction uses a heuristic confidence score
of 0.99.

Scanned documents use the OCR confidence score.

These values are not calibrated probabilities of truth,
authenticity or insurance eligibility.

### Identity verification

For benchmark PDFs, extracted claim and policy identifiers
must match the expected claim context before evidence is
associated with the claim.

For official TXT documents, attachment references are checked
against the synthetic claims manifest.

The attachment relationship does not independently establish
document ownership or authenticity.

## 11. Official Synthetic Cases

| Claim | Declared EUR | Extracted EUR | Difference EUR |
|---|---:|---:|---:|
| CLM-SYN-001 | 1850 | 1850 | 0 |
| CLM-SYN-002 | 4200 | Missing | N/A |
| CLM-SYN-003 | 9800 | 1850 | 7950 |
| CLM-SYN-004 | 3100 | 1850 | 1250 |

Results:

- Four official claim scenarios processed.
- Three TXT attachment occurrences processed.
- One claim without a document.
- One distinct document fingerprint.
- Eighteen structured evidence objects.
- Evidence schema validation passed.
- Evidence ID uniqueness checks passed.

The same synthetic document is intentionally referenced by
multiple claims in the official dataset.

Document reuse and financial discrepancies are observable
signals, not sufficient proof of fraud.

## 12. Evaluation Results

### OCR evaluation

| Metric | Result |
|---|---:|
| Scanned documents | 45 |
| Character Error Rate (CER) | 10.10% |
| Word Error Rate (WER) | 16.62% |
| Mean OCR confidence | 93.28% |

### Information extraction improvement

| Metric | Baseline V1 | Improved V2 |
|---|---:|---:|
| Field accuracy | 96.38% | 96.52% |
| Exact document match | 86.67% | 87.78% |
| Undetected erroneous documents | 1 | 0 |
| Human review rate | 31.11% | 31.11% |

### Final end-to-end evaluation

| Metric | Result |
|---|---:|
| Documents evaluated | 90 |
| Document classification accuracy | 100% |
| Correct fields | 666/690 |
| Field extraction accuracy | 96.52% |
| Exact document match | 87.78% |
| Missing field detection recall | 100% |
| Missing field detection F1 | 90.91% |
| Contradiction detection F1 | 100% |
| Human review rate | 31.11% |
| Successful document processing | 62/90 |
| Documents referred for review | 28/90 |
| Intentional anomalies referred | 20/20 |
| Undetected erroneous documents | 0 |
| Generated evidence objects | 584 |
| Documents with evidence | 81 |
| Documents with schema errors | 0 |
| Documents with duplicate evidence IDs | 0 |
| PDF association check violations | 0 |

### Performance by document quality

| Quality | Documents | Field Accuracy | Human Review |
|---|---:|---:|---:|
| Digital | 45 | 100% | 22.22% |
| High | 15 | 100% | 13.33% |
| Medium | 15 | 100% | 26.67% |
| Low | 15 | 79.13% | 80.00% |

### Processing time

Two complete evaluations were performed locally on CPU.

| Metric | Run 1 | Run 2 |
|---|---:|---:|
| Total runtime | 50.83 s | 55.88 s |
| Mean per document | 0.561 s | 0.617 s |
| Mean digital PDF | 0.0106 s | 0.0138 s |
| Mean scanned PDF | 1.111 s | 1.220 s |

Extraction results were identical across both runs.

Runtime is hardware-dependent and may vary.

## 13. Testing

Run the integration tests:

    python -m scripts.test_evidence_builder
    python -m scripts.test_document_agent
    python -m scripts.test_official_document_cases
    python -m scripts.test_document_robustness

Run the component evaluations:

    python -m scripts.evaluate_pdf_extractor
    python -m scripts.evaluate_ocr_engine
    python -m scripts.evaluate_document_classifier
    python -m scripts.evaluate_information_extractor

Run the full end-to-end benchmark:

    python -m scripts.evaluate_document_agent

The evaluation scripts save JSON results under:

    results/document/

### Test results

- PDF integration tests: 8/8 passed.
- Robustness tests: 11/11 passed.
- Official synthetic claim scenarios: 4/4 processed.

Robustness scenarios include missing files, empty files,
corrupted PDFs, unsupported formats, unknown document types,
multipage PDFs, incorrect claim and policy identifiers,
unverified attachments and password-protected PDFs.

## 14. Downstream Integration Requirements

The Orchestrator and Fraud Agent should preserve:

- Evidence identifiers.
- Source references.
- Document fingerprints.
- Extracted amounts.
- Attachment verification status.
- Document identity verification status.
- Consistency issues.
- Human review requirements.

Evidence from incomplete or contradictory documents may
still contain valid individual observations.

Such evidence must not bypass unresolved review requirements.

The global decision must distinguish document processing
success from insurance coverage and fraud-risk assessment.

## 15. Limitations

- Evaluation is based on synthetic documents.
- Digital and scanned variants are not independent samples.
- Semantic rules were refined using observed benchmark errors.
- Generalization to unseen insurance layouts is not established.
- Low-quality scans remain challenging.
- OCR confidence is not a calibrated field accuracy probability.
- Multipage PDFs require human review.
- TXT support is limited to the official synthetic format.
- Document fingerprints do not establish document authenticity.
- Schema validation does not guarantee semantic correctness.
- No supervised fraud prediction is performed by this agent.
- Full multi-agent decision performance must be evaluated
  separately.

## 16. Future Improvements

- Multipage and mixed-format PDF processing.
- Field-level OCR confidence estimation.
- Layout-aware document extraction.
- Independent evaluation on unseen document templates.
- Expanded multilingual document support.
- Configurable insurance business vocabularies.
- Improved document provenance and authenticity checks.

## 17. Cost

The document pipeline runs locally on CPU.

No paid cloud inference or external OCR API is required.

The marginal external API cost is zero, excluding local
hardware, electricity and infrastructure costs.

## 18. Author

Reda El Alami Idrissi

VeriClaim — HackShield 2026

Document Understanding, OCR, Information Extraction and
EvidenceStore Integration.
