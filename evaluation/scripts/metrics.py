"""Reusable evaluation metrics for VeriClaim."""

from statistics import mean, median


def safe_divide(numerator, denominator):

    return (
        numerator / denominator
        if denominator else None
    )


def classification_metrics(
    expected, predicted, labels
):

    if len(expected) != len(predicted):
        raise ValueError("Different input lengths")

    if not expected:
        raise ValueError("Empty evaluation dataset")

    labels = list(labels)

    if len(labels) != len(set(labels)):
        raise ValueError("Duplicate labels")

    if not set(expected + predicted).issubset(labels):
        raise ValueError("Unexpected classification label")

    matrix = {
        actual: {
            prediction: 0
            for prediction in labels
        }
        for actual in labels
    }

    for actual, prediction in zip(
        expected, predicted
    ):

        matrix[actual][prediction] += 1

    total = len(expected)

    per_class = {}

    for label in labels:

        tp = matrix[label][label]

        fp = sum(
            matrix[actual][label]
            for actual in labels
            if actual != label
        )

        fn = sum(
            matrix[label][prediction]
            for prediction in labels
            if prediction != label
        )

        tn = total - tp - fp - fn

        per_class[label] = {
            "support": tp + fn,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": safe_divide(tp, tp + fp),
            "recall": safe_divide(tp, tp + fn),
            "f1": safe_divide(
                2 * tp,
                2 * tp + fp + fn
            ),
            "false_positive_rate": safe_divide(
                fp, fp + tn
            )
        }

    macro = {}

    for metric in ["precision", "recall", "f1"]:

        values = [
            item[metric]
            for item in per_class.values()
            if item[metric] is not None
        ]

        macro[metric] = (
            mean(values) if values else None
        )

    return {
        "total": total,
        "accuracy": sum(
            actual == prediction
            for actual, prediction in zip(
                expected, predicted
            )
        ) / total,
        "labels": labels,
        "confusion_matrix": matrix,
        "per_class": per_class,
        "macro": macro
    }


def rule_metrics(expected, predicted):

    result = classification_metrics(
        expected,
        predicted,
        labels=[
            "triggered",
            "not_triggered",
            "unknown"
        ]
    )

    result["unknown_rate"] = (
        predicted.count("unknown")
        / len(predicted)
    )

    result["assessment_coverage"] = (
        1 - result["unknown_rate"]
    )

    result["expected_unknown_rate"] = (
        expected.count("unknown")
        / len(expected)
    )

    known_targets = [
        (actual, prediction)
        for actual, prediction in zip(
            expected, predicted
        )
        if actual != "unknown"
    ]

    tp = sum(
        actual == "triggered"
        and prediction == "triggered"
        for actual, prediction in known_targets
    )

    fp = sum(
        actual == "not_triggered"
        and prediction == "triggered"
        for actual, prediction in known_targets
    )

    fn = sum(
        actual == "triggered"
        and prediction != "triggered"
        for actual, prediction in known_targets
    )

    negatives = sum(
        actual == "not_triggered"
        for actual, _ in known_targets
    )

    result["contradiction_detection"] = {
        "known_ground_truth_cases": len(known_targets),
        "precision": safe_divide(tp, tp + fp),
        "recall": safe_divide(tp, tp + fn),
        "f1": safe_divide(
            2 * tp,
            2 * tp + fp + fn
        ),
        "false_positive_rate": safe_divide(
            fp, negatives
        ),
        "abstentions_on_known_cases": sum(
            prediction == "unknown"
            for _, prediction in known_targets
        ),
        "unsafe_trigger_on_unknown_cases": sum(
            actual == "unknown"
            and prediction == "triggered"
            for actual, prediction in zip(
                expected, predicted
            )
        )
    }

    return result


def percentile(values, q):

    if not values:
        return None

    if not 0 <= q <= 1:
        raise ValueError("Invalid percentile")

    ordered = sorted(values)

    position = (len(ordered) - 1) * q

    lower = int(position)

    upper = min(
        lower + 1,
        len(ordered) - 1
    )

    weight = position - lower

    return (
        ordered[lower] * (1 - weight)
        + ordered[upper] * weight
    )


def latency_metrics(values):

    if not values:
        raise ValueError("No latency measurements")

    return {
        "samples": len(values),
        "unit": "milliseconds",
        "mean": mean(values),
        "median": median(values),
        "min": min(values),
        "max": max(values),
        "p95": percentile(values, 0.95),
        "p99": percentile(values, 0.99)
    }
