"""Tests for the independent evaluation metrics."""

from math import isclose

from metrics import (
    classification_metrics,
    rule_metrics,
    latency_metrics,
    percentile
)


def test_perfect_classification():

    labels = [
        "triggered",
        "not_triggered",
        "unknown"
    ]

    result = rule_metrics(labels, labels)

    assert result["accuracy"] == 1.0
    assert result["macro"]["f1"] == 1.0

    detection = result["contradiction_detection"]

    assert detection["precision"] == 1.0
    assert detection["recall"] == 1.0
    assert detection["false_positive_rate"] == 0.0


def test_false_positive_and_false_negative():

    result = rule_metrics(
        [
            "triggered",
            "triggered",
            "not_triggered",
            "not_triggered"
        ],
        [
            "triggered",
            "not_triggered",
            "triggered",
            "not_triggered"
        ]
    )

    assert result["accuracy"] == 0.5

    detection = result["contradiction_detection"]

    assert detection["precision"] == 0.5
    assert detection["recall"] == 0.5
    assert detection["f1"] == 0.5
    assert detection["false_positive_rate"] == 0.5


def test_unknown_prediction():

    result = rule_metrics(
        ["triggered", "not_triggered"],
        ["unknown", "not_triggered"]
    )

    assert result["unknown_rate"] == 0.5
    assert result["assessment_coverage"] == 0.5

    detection = result["contradiction_detection"]

    assert detection["recall"] == 0.0
    assert detection["abstentions_on_known_cases"] == 1


def test_unknown_ground_truth():

    result = rule_metrics(
        ["unknown"],
        ["triggered"]
    )

    detection = result["contradiction_detection"]

    assert result["accuracy"] == 0.0
    assert detection["known_ground_truth_cases"] == 0
    assert detection["precision"] is None
    assert detection["recall"] is None
    assert detection["unsafe_trigger_on_unknown_cases"] == 1


def test_no_positive_cases():

    result = rule_metrics(
        ["not_triggered", "not_triggered"],
        ["not_triggered", "not_triggered"]
    )

    detection = result["contradiction_detection"]

    assert detection["precision"] is None
    assert detection["recall"] is None
    assert detection["false_positive_rate"] == 0.0


def test_confusion_matrix():

    result = classification_metrics(
        ["covered", "not_covered", "undetermined"],
        ["covered", "undetermined", "undetermined"],
        ["covered", "not_covered", "undetermined"]
    )

    matrix = result["confusion_matrix"]

    assert matrix["covered"]["covered"] == 1

    assert matrix["not_covered"]["undetermined"] == 1

    assert isclose(result["accuracy"], 2 / 3)


def test_latency_metrics():

    result = latency_metrics([10, 20, 30, 40, 50])

    assert result["mean"] == 30
    assert result["median"] == 30
    assert result["min"] == 10
    assert result["max"] == 50

    assert isclose(result["p95"], 48.0)
    assert isclose(result["p99"], 49.6)


def test_single_latency():

    assert percentile([25], 0.95) == 25
    assert percentile([25], 0.99) == 25
