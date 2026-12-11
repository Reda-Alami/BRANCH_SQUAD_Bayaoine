"""Document Agent, R04 adapter and graph compatibility tests."""

import json

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from reportlab.pdfgen import canvas

from agents.document_agent import DocumentAgent
from agents.evidence_builder import EvidenceBuilder

from src.integration.document_fact_adapter import (
    DocumentFactAdapter
)

from src.graph.graph_builder import (
    prepare_document_nodes
)

from src.fraud.document_rule import (
    evaluate_document_rule
)


ROOT = Path(__file__).resolve().parents[1]

CLAIM = {
    "claim_id": "CLM-EVAL-R04-001",
    "policy_id": "POL-EVAL-R04-001"
}


def create_pdf(path, document_type, incident_date):

    titles = {
        "accident_report": "ACCIDENT REPORT",
        "accident_statement": "ACCIDENT STATEMENT"
    }

    pdf = canvas.Canvas(str(path))

    lines = [
        titles[document_type],
        f"Document ID: DOC-{path.stem.upper()}",
        f"Claim ID: {CLAIM['claim_id']}",
        f"Policy ID: {CLAIM['policy_id']}",
        f"Incident Date: {incident_date}",
        "Incident Type: collision",
        "Description: Lateral impact while parking."
    ]

    y = 780

    for line in lines:
        pdf.drawString(50, y, line)
        y -= 30

    pdf.save()


@pytest.fixture
def workspace():

    with TemporaryDirectory(
        prefix="r04-evaluation-",
        dir=ROOT / "data"
    ) as directory:

        yield Path(directory)


def process_document(path):

    result = DocumentAgent().process(
        file_path=str(path),
        expected_claim_id=CLAIM["claim_id"],
        expected_policy_id=CLAIM["policy_id"]
    )

    assert result["status"] == "success", result

    evidences = deepcopy(result["evidences"])

    for evidence in evidences:

        fragment = evidence["source_ref"].partition("#")[2]

        evidence["source_ref"] = (
            path.relative_to(ROOT).as_posix()
            + "#" + fragment
        )

    return evidences, result


def enrich(evidences, result, claim=None):

    return DocumentFactAdapter().enrich(
        evidences=evidences,
        document_result=result,
        claim=CLAIM if claim is None else claim,
        is_synthetic=True
    )


def facts_only(evidences):

    return [
        evidence for evidence in evidences
        if "fact_type" in evidence["attributes"]
    ]


def make_store(evidences):

    store = {
        "claim_id": CLAIM["claim_id"],
        "domain": "auto",
        "evidences": evidences,
        "fraud": {
            "score": 0.0,
            "signals": []
        },
        "consistency": {
            "status": "consistent",
            "issues": []
        }
    }

    EvidenceBuilder().validate_store(store)

    return store


def evaluate(evidences, allow_mock=True):

    store = make_store(evidences)

    documents = prepare_document_nodes(store)

    evidence_by_id = {
        evidence["evidence_id"]: evidence
        for evidence in evidences
    }

    graph_rows = []

    for document in documents:

        evidence = evidence_by_id[
            document["evidence_id"]
        ]

        graph_rows.append({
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
            "claim_id": CLAIM["claim_id"],
            "document_evidences": graph_rows
        },
        confidence_threshold=0.75,
        allow_mock=allow_mock
    )


def make_pair(workspace, second_date):

    first = workspace / "report.pdf"
    second = workspace / "statement.pdf"

    create_pdf(
        first,
        "accident_report",
        "2026-11-17"
    )

    create_pdf(
        second,
        "accident_statement",
        second_date
    )

    all_evidences = []

    for path in [first, second]:

        original, result = process_document(path)

        enriched, issues = enrich(original, result)

        assert not issues
        assert len(facts_only(enriched)) == 1

        all_evidences.extend(enriched)

    return all_evidences


def test_consistent_documents(workspace):

    evidences = make_pair(workspace, "2026-11-17")

    assessment = evaluate(evidences)

    assert assessment["status"] == "not_triggered"
    assert not assessment["contradictions"]


def test_contradictory_documents(workspace):

    evidences = make_pair(workspace, "2026-11-20")

    assessment = evaluate(evidences)

    assert assessment["status"] == "triggered"
    assert len(assessment["contradictions"]) == 1
    assert len(assessment["evidence_ids"]) == 2

    print("\nR04 explanation:", assessment["explanation"])


def test_single_document(workspace):

    path = workspace / "report.pdf"

    create_pdf(path, "accident_report", "2026-11-17")

    original, result = process_document(path)

    enriched, issues = enrich(original, result)

    assert not issues

    assessment = evaluate(enriched)

    assert assessment["status"] == "unknown"


def test_wrong_claim_context(workspace):

    path = workspace / "report.pdf"

    create_pdf(path, "accident_report", "2026-11-17")

    original, result = process_document(path)

    wrong_claim = {
        **CLAIM,
        "claim_id": "CLM-OTHER-001"
    }

    enriched, issues = enrich(
        original,
        result,
        claim=wrong_claim
    )

    assert not facts_only(enriched)
    assert any(
        "r04_unverified_context" in issue
        for issue in issues
    )


def test_modified_source(workspace):

    path = workspace / "report.pdf"

    create_pdf(path, "accident_report", "2026-11-17")

    original, result = process_document(path)

    create_pdf(path, "accident_report", "2026-11-20")

    enriched, issues = enrich(original, result)

    assert not facts_only(enriched)
    assert any(
        "r04_source_hash_mismatch" in issue
        for issue in issues
    )


def test_low_confidence(workspace):

    evidences = make_pair(workspace, "2026-11-20")

    for evidence in facts_only(evidences):
        evidence["confidence"] = 0.40

    assessment = evaluate(evidences)

    assert assessment["status"] == "unknown"


def test_invalid_date(workspace):

    path = workspace / "report.pdf"

    create_pdf(path, "accident_report", "2026-11-17")

    original, result = process_document(path)

    result["fields"]["incident_date"] = "2026-02-30"

    for evidence in original:

        if evidence["attributes"]["field"] == "incident_date":

            evidence["attributes"]["value"] = "2026-02-30"

    enriched, issues = enrich(original, result)

    assert not facts_only(enriched)
    assert any(
        "r04_invalid_fact_value" in issue
        for issue in issues
    )


def test_synthetic_evidence_disabled_in_production(workspace):

    evidences = make_pair(workspace, "2026-11-20")

    assessment = evaluate(
        evidences,
        allow_mock=False
    )

    assert assessment["status"] == "unknown"


def test_original_evidence_preserved(workspace):

    path = workspace / "report.pdf"

    create_pdf(path, "accident_report", "2026-11-17")

    original, result = process_document(path)

    snapshot = deepcopy(original)

    enriched, issues = enrich(original, result)

    assert original == snapshot
    assert len(enriched) == len(original)
    assert not issues

    assert [
        e["evidence_id"] for e in enriched
    ] == [
        e["evidence_id"] for e in original
    ]


def test_graph_document_provenance(workspace):

    evidences = make_pair(workspace, "2026-11-17")

    documents = prepare_document_nodes(
        make_store(evidences)
    )

    assert len(documents) == 2

    assert len({
        doc["document_id"]
        for doc in documents
    }) == 2

    for document in documents:

        assert len(document["file_hash"]) == 64
        assert document["is_synthetic"] is True

        path = ROOT / document["source_path"]

        assert path.is_file()
