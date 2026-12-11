"""Structured damage declarations and R03 compatibility tests."""

import json

from copy import deepcopy

import pytest

from agents.evidence_builder import EvidenceBuilder

from src.integration.structured_damage_adapter import (
    StructuredDamageAdapter
)

from src.fraud.visual_rule import evaluate_visual_rule


SOURCE = "data/test-claim.json#"

CLAIM = {
    "claim_id": "CLM-EVAL-R03-001",
    "domain": "auto",
    "declared_damage_types": ["dent"],
    "declaration_exhaustive": True
}


@pytest.fixture
def adapter():
    return StructuredDamageAdapter()


def build_declaration(adapter, claim=None):

    return adapter.process(
        claim=CLAIM if claim is None else claim,
        source_ref=SOURCE,
        is_synthetic=True
    )


def make_detection(
    adapter,
    damage_type,
    confidence=0.95,
    confirmed=True
):

    class_id = next(
        key for key, value in adapter.classes.items()
        if value == damage_type
    )

    attrs = {
        "class_id": class_id,
        "damage_type": damage_type,
        "bounding_box": [80, 40, 160, 160],
        "mask_area_ratio": 0.04,
        "same_vehicle_confirmed": confirmed,
        "same_incident_confirmed": confirmed,
        "comparison_scope_confirmed": confirmed,
        "image_coverage_adequate": confirmed,
        "model_version": "mock-only",
        "is_mock": True,
        "is_synthetic": True
    }

    return {
        "evidence_id": f"ev-image-test-{class_id}",
        "source_ref": f"mock://image/{class_id}",
        "confidence": confidence,
        "class_id": class_id,
        "damage_type": damage_type,
        "is_mock": True,
        "attributes_json": json.dumps(attrs)
    }


def evaluate(declarations, detections, allow_mock=True):

    rows = [
        {
            "evidence_id": e["evidence_id"],
            "source_ref": e["source_ref"],
            "confidence": e["confidence"],
            "attributes_json": json.dumps(
                e["attributes"]
            )
        }
        for e in declarations
    ]

    return evaluate_visual_rule(
        graph_data={
            "claim_id": CLAIM["claim_id"],
            "declarations": rows,
            "detections": detections
        },
        confidence_threshold=0.75,
        allow_mock=allow_mock
    )


def test_valid_declaration(adapter):

    evidences, issues = build_declaration(adapter)

    assert len(evidences) == 1
    assert not issues

    EvidenceBuilder().validate_evidence(evidences[0])

    assert evidences[0]["evidence_id"] == (
        "ev-form-declared-damage"
    )


def test_all_supported_categories(adapter):

    claim = {
        **CLAIM,
        "declared_damage_types": list(
            adapter.classes.values()
        )
    }

    evidences, issues = build_declaration(
        adapter, claim
    )

    assert not issues

    assert len(
        evidences[0]["attributes"][
            "declared_damage_types"
        ]
    ) == 7


def test_missing_declaration(adapter):

    evidences, issues = build_declaration(
        adapter,
        {"claim_id": CLAIM["claim_id"]}
    )

    assert not evidences
    assert not issues

    assessment = evaluate([], [])

    assert assessment["status"] == "unknown"


def test_unknown_damage_category(adapter):

    claim = {
        **CLAIM,
        "declared_damage_types": ["engine_failure"]
    }

    evidences, issues = build_declaration(
        adapter, claim
    )

    assert not evidences
    assert "r03_unknown_damage_category" in issues


def test_duplicate_categories(adapter):

    claim = {
        **CLAIM,
        "declared_damage_types": ["dent", "dent"]
    }

    evidences, issues = build_declaration(
        adapter, claim
    )

    assert not evidences
    assert "r03_duplicate_damage_categories" in issues


@pytest.mark.parametrize(
    "value",
    [None, [], "dent", 42]
)
def test_invalid_damage_types(adapter, value):

    claim = {
        **CLAIM,
        "declared_damage_types": value
    }

    evidences, issues = build_declaration(
        adapter, claim
    )

    assert not evidences
    assert "r03_invalid_damage_types" in issues


@pytest.mark.parametrize(
    "value",
    [None, "true", 1, "false"]
)
def test_invalid_exhaustive_flag(adapter, value):

    claim = {
        **CLAIM,
        "declaration_exhaustive": value
    }

    evidences, issues = build_declaration(
        adapter, claim
    )

    assert not evidences
    assert "r03_invalid_exhaustive_flag" in issues


def test_non_exhaustive_declaration(adapter):

    claim = {
        **CLAIM,
        "declaration_exhaustive": False
    }

    declarations, issues = build_declaration(
        adapter, claim
    )

    assert len(declarations) == 1
    assert "r03_non_exhaustive_declaration" in issues

    detection = make_detection(
        adapter, "broken_glass"
    )

    assessment = evaluate(
        declarations, [detection]
    )

    assert assessment["status"] == "unknown"


def test_consistent_visual_evidence(adapter):

    declarations, _ = build_declaration(adapter)

    detection = make_detection(adapter, "dent")

    assessment = evaluate(
        declarations, [detection]
    )

    assert assessment["status"] == "not_triggered"
    assert not assessment["unexpected_damage_types"]


def test_contradictory_visual_evidence(adapter):

    declarations, _ = build_declaration(adapter)

    detection = make_detection(
        adapter, "broken_glass"
    )

    assessment = evaluate(
        declarations, [detection]
    )

    assert assessment["status"] == "triggered"

    assert assessment["unexpected_damage_types"] == [
        "broken_glass"
    ]

    assert len(assessment["evidence_ids"]) == 2

    print("\nR03 explanation:", assessment["explanation"])


def test_low_confidence_detection(adapter):

    declarations, _ = build_declaration(adapter)

    detection = make_detection(
        adapter,
        "broken_glass",
        confidence=0.40
    )

    assessment = evaluate(
        declarations, [detection]
    )

    assert assessment["status"] == "unknown"


def test_unconfirmed_visual_context(adapter):

    declarations, _ = build_declaration(adapter)

    detection = make_detection(
        adapter,
        "broken_glass",
        confirmed=False
    )

    assessment = evaluate(
        declarations, [detection]
    )

    assert assessment["status"] == "unknown"


def test_no_visual_evidence(adapter):

    declarations, _ = build_declaration(adapter)

    assessment = evaluate(declarations, [])

    assert assessment["status"] == "unknown"


def test_mock_disabled(adapter):

    declarations, _ = build_declaration(adapter)

    detection = make_detection(
        adapter, "broken_glass"
    )

    assessment = evaluate(
        declarations,
        [detection],
        allow_mock=False
    )

    assert assessment["status"] == "unknown"


def test_original_claim_preserved(adapter):

    claim = deepcopy(CLAIM)
    snapshot = deepcopy(claim)

    build_declaration(adapter, claim)

    assert claim == snapshot


def test_source_reference(adapter):

    declarations, _ = build_declaration(adapter)

    evidence = declarations[0]

    assert evidence["source_ref"] == (
        "data/test-claim.json#/declared_damage_types"
    )

    assert evidence["attributes"][
        "declaration_exhaustive_source_ref"
    ] == (
        "data/test-claim.json#/declaration_exhaustive"
    )


def test_no_inference_from_free_text(adapter):

    claim = {
        "claim_id": CLAIM["claim_id"],
        "incident_description": (
            "Broken glass and multiple dents."
        )
    }

    evidences, issues = build_declaration(
        adapter, claim
    )

    assert not evidences
    assert not issues
