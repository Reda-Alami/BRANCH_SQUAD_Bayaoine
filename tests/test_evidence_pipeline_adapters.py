"""Integration tests for the enriched EvidencePipeline."""

import json

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from reportlab.pdfgen import canvas

from src.integration.evidence_pipeline import EvidencePipeline
from src.graph.graph_builder import prepare_document_nodes
from src.fraud.document_rule import evaluate_document_rule


ROOT = Path(__file__).resolve().parents[1]

CLAIM_ID = "CLM-EVAL-PIPELINE-001"
POLICY_ID = "POL-SYN-AUTO-001"


@pytest.fixture
def workspace():

    with TemporaryDirectory(
        prefix="pipeline-evaluation-",
        dir=ROOT / "data"
    ) as directory:

        yield Path(directory)


def create_document(path, title, lines):

    pdf = canvas.Canvas(str(path))

    y = 780

    for line in [title, *lines]:

        pdf.drawString(50, y, line)
        y -= 30

    pdf.save()


def create_claim(workspace, second_date="2026-11-17"):

    common = [
        f"Claim ID: {CLAIM_ID}",
        f"Policy ID: {POLICY_ID}"
    ]

    create_document(
        workspace / "report.pdf",
        "ACCIDENT REPORT",
        [
            "Document ID: DOC-EVAL-REPORT-001",
            *common,
            "Incident Date: 2026-11-17",
            "Incident Type: collision",
            "Description: Lateral impact while parking."
        ]
    )

    create_document(
        workspace / "statement.pdf",
        "ACCIDENT STATEMENT",
        [
            "Document ID: DOC-EVAL-STATEMENT-001",
            *common,
            f"Incident Date: {second_date}",
            "Incident Type: collision",
            "Description: Lateral impact while parking."
        ]
    )

    create_document(
        workspace / "estimate.pdf",
        "REPAIR ESTIMATE",
        [
            "Document ID: DOC-EVAL-ESTIMATE-001",
            *common,
            "Issue Date: 2026-11-19",
            "Total Amount: 1850.00 EUR",
            "Currency: EUR"
        ]
    )

    claim = {
        "claim_id": CLAIM_ID,
        "policy_id": POLICY_ID,
        "domain": "auto",
        "incident": {
            "date": "2026-11-17",
            "type": "collision",
            "description": "Lateral impact while parking."
        },
        "estimated_amount_eur": 1850.0,
        "declared_damage_types": ["dent"],
        "declaration_exhaustive": True,
        "attachments": [
            "report.pdf",
            "statement.pdf",
            "estimate.pdf"
        ]
    }

    source = workspace / "claim.json"

    source.write_text(
        json.dumps(claim, indent=2),
        encoding="utf-8"
    )

    return claim, source.relative_to(ROOT).as_posix()


def process_claim(claim, source_ref, synthetic=True):

    pipeline = EvidencePipeline()

    store, documents = pipeline.process(
        claim=claim,
        source_ref=source_ref,
        is_synthetic=synthetic
    )

    pipeline.validator.validate_store(store)

    return store, documents


def evaluate_r04(store):

    documents = prepare_document_nodes(store)

    evidences = {
        evidence["evidence_id"]: evidence
        for evidence in store["evidences"]
    }

    rows = []

    for document in documents:

        evidence = evidences[document["evidence_id"]]

        rows.append({
            "evidence_id": evidence["evidence_id"],
            "source_ref": evidence["source_ref"],
            "confidence": evidence["confidence"],
            "attributes_json": json.dumps(
                evidence["attributes"]
            ),
            "document_id": document["document_id"],
            "document_type": document["document_type"],
            "source_path": document["source_path"],
            "file_hash": document["file_hash"],
            "document_is_synthetic": document["is_synthetic"],
            "document_is_mock": document["is_mock"]
        })

    return evaluate_document_rule(
        graph_data={
            "claim_id": store["claim_id"],
            "document_evidences": rows
        },
        allow_mock=True
    )


def test_structured_declaration_in_pipeline(workspace):

    claim, source = create_claim(workspace)

    store, _ = process_claim(claim, source)

    declarations = [
        evidence
        for evidence in store["evidences"]
        if evidence["evidence_id"] ==
        "ev-form-declared-damage"
    ]

    assert len(declarations) == 1

    assert declarations[0]["attributes"][
        "declared_damage_types"
    ] == ["dent"]


def test_document_facts_in_pipeline(workspace):

    claim, source = create_claim(workspace)

    store, documents = process_claim(claim, source)

    facts = [
        evidence
        for evidence in store["evidences"]
        if "fact_type" in evidence["attributes"]
    ]

    assert len(documents) == 3

    assert len(facts) == 2

    assert all(
        fact["attributes"]["fact_type"] == "incident_date"
        for fact in facts
    )


def test_consistent_documents_r04(workspace):

    claim, source = create_claim(workspace)

    store, _ = process_claim(claim, source)

    assessment = evaluate_r04(store)

    assert assessment["status"] == "not_triggered"


def test_contradictory_documents_r04(workspace):

    claim, source = create_claim(
        workspace,
        second_date="2026-11-20"
    )

    store, _ = process_claim(claim, source)

    assessment = evaluate_r04(store)

    assert assessment["status"] == "triggered"

    assert len(assessment["evidence_ids"]) == 2

    print("\nR04:", assessment["explanation"])


def test_legacy_repair_evidence_preserved(workspace):

    claim, source = create_claim(workspace)

    store, _ = process_claim(claim, source)

    ids = {
        evidence["evidence_id"]
        for evidence in store["evidences"]
    }

    assert "ev-pdf-estimate-date" in ids
    assert "ev-pdf-estimate-amount" in ids


def test_duplicate_document_content(workspace):

    claim, source = create_claim(workspace)

    duplicate = workspace / "duplicate.pdf"

    duplicate.write_bytes(
        (workspace / "report.pdf").read_bytes()
    )

    claim["attachments"].append("duplicate.pdf")

    (ROOT / source).write_text(
        json.dumps(claim),
        encoding="utf-8"
    )

    store, documents = process_claim(claim, source)

    assert len(documents) == 3

    assert "duplicate_attachment_content" in (
        store["consistency"]["issues"]
    )


def test_non_synthetic_flag_propagation(workspace):

    claim, source = create_claim(workspace)

    store, _ = process_claim(
        claim, source, synthetic=False
    )

    relevant = [
        evidence
        for evidence in store["evidences"]
        if evidence["source_type"] == "pdf"
        or evidence["evidence_id"] ==
        "ev-form-declared-damage"
    ]

    assert relevant

    assert all(
        evidence["attributes"].get("is_synthetic") is False
        for evidence in relevant
    )


def test_vision_failure_handling(workspace, monkeypatch):

    from src.integration import evidence_pipeline
    from PIL import Image

    claim, source = create_claim(workspace)

    Image.new(
        "RGB", (640, 480), "gray"
    ).save(workspace / "vehicle.png")

    claim["attachments"].append("vehicle.png")

    (ROOT / source).write_text(
        json.dumps(claim),
        encoding="utf-8"
    )

    class FailingVisionAgent:

        def __init__(self):
            raise RuntimeError("Simulated model failure")

    monkeypatch.setattr(
        evidence_pipeline,
        "VisionAgent",
        FailingVisionAgent
    )

    store, documents = process_claim(claim, source)

    assert len(documents) == 3

    assert any(
        issue.startswith("vision_processing_failed:")
        for issue in store["consistency"]["issues"]
    )

    assert store["consistency"]["status"] == "ambiguous"

    assert not any(
        evidence["source_type"] == "image"
        for evidence in store["evidences"]
    )


def test_missing_currency_blocks_repair_aliases(workspace):

    claim, source = create_claim(workspace)

    create_document(
        workspace / "estimate.pdf",
        "REPAIR ESTIMATE",
        [
            "Document ID: DOC-EVAL-ESTIMATE-001",
            f"Claim ID: {CLAIM_ID}",
            f"Policy ID: {POLICY_ID}",
            "Issue Date: 2026-11-19",
            "Total Amount: 1850.00 EUR"
        ]
    )

    store, documents = process_claim(claim, source)

    ids = {
        evidence["evidence_id"]
        for evidence in store["evidences"]
    }

    assert "ev-pdf-estimate-date" not in ids
    assert "ev-pdf-estimate-amount" not in ids

    assert "missing_field:currency" in (
        store["consistency"]["issues"]
    )

    assert "missing_usable_repair_estimate" in (
        store["consistency"]["issues"]
    )

    assert store["consistency"]["status"] == "ambiguous"


def save_dynamic_claim(claim, source):

    claim["claim_origin"] = "user_created"

    (ROOT / source).write_text(
        json.dumps(claim, indent=2),
        encoding="utf-8"
    )


def test_dynamic_cross_claim_attachment(workspace):

    claim, source = create_claim(workspace)

    with TemporaryDirectory(
        prefix="other-claim-",
        dir=ROOT / "data"
    ) as directory:

        external = Path(directory) / "external.pdf"

        external.write_bytes(
            (workspace / "report.pdf").read_bytes()
        )

        claim["attachments"].append(
            "../" + external.parent.name + "/external.pdf"
        )

        save_dynamic_claim(claim, source)

        store, documents = process_claim(claim, source)

        assert len(documents) == 3

        assert "invalid_attachment_path" in (
            store["consistency"]["issues"]
        )


def test_dynamic_absolute_external_path(workspace):

    claim, source = create_claim(workspace)

    with TemporaryDirectory() as directory:

        external = Path(directory) / "external.pdf"

        external.write_bytes(
            (workspace / "report.pdf").read_bytes()
        )

        claim["attachments"].append(
            str(external.resolve())
        )

        save_dynamic_claim(claim, source)

        store, documents = process_claim(claim, source)

        assert len(documents) == 3

        assert "invalid_attachment_path" in (
            store["consistency"]["issues"]
        )


def test_dynamic_symlink_escape(workspace):

    claim, source = create_claim(workspace)

    with TemporaryDirectory() as directory:

        external = Path(directory) / "external.pdf"

        external.write_bytes(
            (workspace / "report.pdf").read_bytes()
        )

        link = workspace / "linked.pdf"
        link.symlink_to(external)

        claim["attachments"].append("linked.pdf")

        save_dynamic_claim(claim, source)

        store, documents = process_claim(claim, source)

        assert len(documents) == 3

        assert "invalid_attachment_path" in (
            store["consistency"]["issues"]
        )


def test_dynamic_duplicate_content(workspace):

    claim, source = create_claim(workspace)

    duplicate = workspace / "duplicate.pdf"

    duplicate.write_bytes(
        (workspace / "report.pdf").read_bytes()
    )

    claim["attachments"].append("duplicate.pdf")

    save_dynamic_claim(claim, source)

    store, documents = process_claim(claim, source)

    assert len(documents) == 3

    assert "duplicate_attachment_content" in (
        store["consistency"]["issues"]
    )


def test_dynamic_unsupported_attachment(workspace):

    claim, source = create_claim(workspace)

    (workspace / "unsupported.txt").write_text(
        "Unsupported attachment test",
        encoding="utf-8"
    )

    claim["attachments"].append("unsupported.txt")

    save_dynamic_claim(claim, source)

    store, documents = process_claim(claim, source)

    assert len(documents) == 3

    assert "unsupported_dynamic_attachment" in (
        store["consistency"]["issues"]
    )


def test_dynamic_missing_attachment(workspace):

    claim, source = create_claim(workspace)

    claim["attachments"].append("missing.pdf")

    save_dynamic_claim(claim, source)

    store, documents = process_claim(claim, source)

    assert len(documents) == 3

    assert "missing_attachment:missing.pdf" in (
        store["consistency"]["issues"]
    )

    assert store["consistency"]["status"] == "ambiguous"


def test_claim_source_mismatch(workspace):

    claim, source = create_claim(workspace)

    # Modify in-memory data without updating the source.
    claim["estimated_amount_eur"] = 9500.0

    with pytest.raises(
        ValueError,
        match="claim_source_mismatch"
    ):

        process_claim(claim, source)


def test_invalid_claim_source_pointer(workspace):

    claim, source = create_claim(workspace)

    with pytest.raises(
        ValueError,
        match="invalid_claim_source_content"
    ):

        process_claim(
            claim,
            source + "#/nonexistent"
        )


def test_document_modified_during_processing(
    workspace, monkeypatch
):

    claim, source = create_claim(workspace)

    pipeline = EvidencePipeline()

    original_process = pipeline.document.process

    def modified_process(claim, path, **kwargs):

        result = original_process(
            claim, path, **kwargs
        )

        if Path(path).name == "estimate.pdf":

            with open(path, "ab") as file:
                file.write(b"\nModified after extraction")

        return result

    monkeypatch.setattr(
        pipeline.document,
        "process",
        modified_process
    )

    store, documents = pipeline.process(
        claim=claim,
        source_ref=source,
        is_synthetic=True
    )

    ids = {
        evidence["evidence_id"]
        for evidence in store["evidences"]
    }

    assert "ev-pdf-estimate-date" not in ids
    assert "ev-pdf-estimate-amount" not in ids

    assert "document_source_changed:estimate.pdf" in (
        store["consistency"]["issues"]
    )

    assert not any(
        "estimate.pdf#" in e.get("source_ref", "")
        for e in store["evidences"]
    )


def test_invalid_document_evidence_hash(
    workspace, monkeypatch
):

    claim, source = create_claim(workspace)

    pipeline = EvidencePipeline()

    original_process = pipeline.document.process

    def corrupted_process(claim, path, **kwargs):

        original, derived, result = original_process(
            claim, path, **kwargs
        )

        if Path(path).name == "estimate.pdf":

            for evidence in original + derived:

                evidence["attributes"][
                    "document_sha256"
                ] = "0" * 64

        return original, derived, result

    monkeypatch.setattr(
        pipeline.document,
        "process",
        corrupted_process
    )

    store, documents = pipeline.process(
        claim=claim,
        source_ref=source,
        is_synthetic=True
    )

    assert "document_evidence_hash_mismatch:estimate.pdf" in (
        store["consistency"]["issues"]
    )

    assert not any(
        "estimate.pdf#" in e.get("source_ref", "")
        for e in store["evidences"]
    )
