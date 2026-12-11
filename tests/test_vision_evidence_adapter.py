"""Vision evidence validation and R03 compatibility tests."""

import hashlib
import json

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from PIL import Image

from agents.evidence_builder import EvidenceBuilder

from src.integration.vision_evidence_adapter import (
    VisionEvidenceAdapter
)

from src.integration.structured_damage_adapter import (
    StructuredDamageAdapter
)

from src.graph.graph_builder import prepare_damage_nodes

from src.fraud.visual_rule import evaluate_visual_rule


ROOT = Path(__file__).resolve().parents[1]

CLAIM_ID = "CLM-EVAL-VISION-001"


@pytest.fixture
def adapter():
    return VisionEvidenceAdapter()


@pytest.fixture
def sample():

    with TemporaryDirectory(
        prefix="vision-evaluation-",
        dir=ROOT / "data"
    ) as directory:

        path = Path(directory) / "vehicle.png"

        Image.new(
            "RGB", (640, 480), color="gray"
        ).save(path)

        relative = path.relative_to(ROOT).as_posix()

        digest = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        evidence = {
            "evidence_id": "ev-image-evaluation-001",
            "source_type": "image",
            "source_ref": relative + "#detection-0",
            "claim": "Simulated detection of dent",
            "confidence": 0.95,
            "attributes": {
                "class_id": 2,
                "damage_type": "dent",
                "bounding_box": [80, 40, 160, 160],
                "mask_area_ratio": 0.04,
                "model_version": "mock-only",
                "is_mock": True,
                "is_synthetic": True,
                "image_sha256": digest
            }
        }

        context = {
            relative: {
                "claim_id": CLAIM_ID,
                "image_sha256": digest,
                "verification_method": "synthetic_fixture",
                "verification_ref": "mock://verification/001",
                "same_vehicle_confirmed": True,
                "same_incident_confirmed": True,
                "comparison_scope_confirmed": True,
                "image_coverage_adequate": True
            }
        }

        yield path, evidence, context


def enrich(adapter, evidence, context=None, synthetic=True):

    return adapter.enrich(
        [evidence],
        claim_id=CLAIM_ID,
        trusted_context=context,
        is_synthetic=synthetic
    )


def test_valid_evidence(adapter, sample):

    _, evidence, context = sample

    result, issues = enrich(
        adapter, evidence, context
    )

    assert len(result) == 1
    assert not issues

    EvidenceBuilder().validate_evidence(result[0])


def test_no_verified_context(adapter, sample):

    _, evidence, _ = sample

    result, issues = enrich(adapter, evidence)

    assert len(result) == 1
    assert issues

    assert all(
        result[0]["attributes"][field] is False
        for field in adapter.CONFIRMATION_FIELDS
    )


def test_untrusted_confirmation_flags(adapter, sample):

    _, evidence, _ = sample

    for field in adapter.CONFIRMATION_FIELDS:
        evidence["attributes"][field] = True

    result, issues = enrich(adapter, evidence)

    assert issues

    assert all(
        result[0]["attributes"][field] is False
        for field in adapter.CONFIRMATION_FIELDS
    )


def test_wrong_claim_context(adapter, sample):

    _, evidence, context = sample

    record = next(iter(context.values()))

    record["claim_id"] = "CLM-OTHER-001"

    result, issues = enrich(
        adapter, evidence, context
    )

    assert len(result) == 1
    assert issues

    assert not result[0]["attributes"][
        "same_vehicle_confirmed"
    ]


def test_wrong_context_hash(adapter, sample):

    _, evidence, context = sample

    record = next(iter(context.values()))

    record["image_sha256"] = "0" * 64

    result, issues = enrich(
        adapter, evidence, context
    )

    assert len(result) == 1
    assert issues

    assert not result[0]["attributes"][
        "same_incident_confirmed"
    ]


def test_modified_image(adapter, sample):

    path, evidence, context = sample

    Image.new(
        "RGB", (640, 480), color="red"
    ).save(path)

    result, issues = enrich(
        adapter, evidence, context
    )

    assert not result

    assert any(
        "vision_source_hash_mismatch" in issue
        for issue in issues
    )


def test_invalid_class_mapping(adapter, sample):

    _, evidence, context = sample

    evidence["attributes"]["damage_type"] = "broken_glass"

    result, issues = enrich(
        adapter, evidence, context
    )

    assert not result

    assert any(
        "vision_invalid_class" in issue
        for issue in issues
    )


@pytest.mark.parametrize(
    "confidence",
    [-0.1, 1.1, float("nan"), True, "0.95"]
)
def test_invalid_confidence(adapter, sample, confidence):

    _, evidence, context = sample

    evidence["confidence"] = confidence

    result, issues = enrich(
        adapter, evidence, context
    )

    assert not result

    assert any(
        "vision_invalid_confidence" in issue
        for issue in issues
    )


@pytest.mark.parametrize(
    "bbox",
    [
        [100, 100, 50, 50],
        [-1, 10, 100, 100],
        [0, 0, 100],
        [0, 0, float("nan"), 100]
    ]
)
def test_invalid_bounding_box(adapter, sample, bbox):

    _, evidence, context = sample

    evidence["attributes"]["bounding_box"] = bbox

    result, issues = enrich(
        adapter, evidence, context
    )

    assert not result

    assert any(
        "vision_invalid_bbox" in issue
        for issue in issues
    )


@pytest.mark.parametrize("ratio", [-0.1, 1.1])
def test_invalid_mask_ratio(adapter, sample, ratio):

    _, evidence, context = sample

    evidence["attributes"]["mask_area_ratio"] = ratio

    result, issues = enrich(
        adapter, evidence, context
    )

    assert not result

    assert any(
        "vision_invalid_mask" in issue
        for issue in issues
    )


def test_mock_disabled_in_production(adapter, sample):

    _, evidence, context = sample

    result, issues = enrich(
        adapter, evidence, context,
        synthetic=False
    )

    assert not result

    assert any(
        "vision_synthetic_disabled" in issue
        for issue in issues
    )


def test_original_evidence_preserved(adapter, sample):

    _, evidence, context = sample

    snapshot = deepcopy(evidence)

    enrich(adapter, evidence, context)

    assert evidence == snapshot


def test_missing_source(adapter, sample):

    path, evidence, context = sample

    path.unlink()

    result, issues = enrich(
        adapter, evidence, context
    )

    assert not result
    assert issues


def test_absolute_source_path(adapter, sample):

    path, evidence, context = sample

    evidence["source_ref"] = (
        str(path.resolve()) + "#detection-0"
    )

    result, issues = enrich(
        adapter, evidence, context
    )

    assert not result
    assert issues


def test_graph_damage_preparation(adapter, sample):

    _, evidence, context = sample

    result, issues = enrich(
        adapter, evidence, context
    )

    assert not issues

    store = {
        "claim_id": CLAIM_ID,
        "domain": "auto",
        "evidences": result,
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

    damages = prepare_damage_nodes(store)

    assert len(damages) == 1

    assert damages[0]["class_id"] == 2
    assert damages[0]["damage_type"] == "dent"


@pytest.mark.parametrize(
    "declared_type,expected",
    [
        ("dent", "not_triggered"),
        ("broken_glass", "triggered")
    ]
)
def test_r03_compatibility(
    adapter, sample, declared_type, expected
):

    _, evidence, context = sample

    images, issues = enrich(
        adapter, evidence, context
    )

    assert not issues

    declarations, issues = (
        StructuredDamageAdapter().process(
            claim={
                "claim_id": CLAIM_ID,
                "declared_damage_types": [
                    declared_type
                ],
                "declaration_exhaustive": True
            },
            source_ref="data/test-claim.json#",
            is_synthetic=True
        )
    )

    assert not issues

    declaration_rows = [
        {
            **item,
            "attributes_json": json.dumps(
                item["attributes"]
            )
        }
        for item in declarations
    ]

    detection_rows = [
        {
            **item,
            "class_id": item["attributes"]["class_id"],
            "damage_type": item["attributes"]["damage_type"],
            "is_mock": item["attributes"]["is_mock"],
            "attributes_json": json.dumps(
                item["attributes"]
            )
        }
        for item in images
    ]

    assessment = evaluate_visual_rule(
        graph_data={
            "claim_id": CLAIM_ID,
            "declarations": declaration_rows,
            "detections": detection_rows
        },
        confidence_threshold=0.75,
        allow_mock=True
    )

    assert assessment["status"] == expected

    print("\nR03:", assessment["explanation"])
