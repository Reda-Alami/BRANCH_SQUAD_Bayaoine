from src.fraud.models import (
    RuleResult,
    FraudAssessment
)

from src.fraud.risk_config import (
    RULE_WEIGHTS,
    RULE_NAMES,
    VALID_RULE_STATUSES,
    CORRELATED_RULES,
    CORRELATION_DISCOUNT,
    RISK_REVIEW_THRESHOLD,
    REVIEW_ON_UNKNOWN_RULES,
    ALLOW_MOCK_DEFAULT,
    SCORING_VERSION
)


def unique_values(values):
    """Remove duplicates while preserving order."""

    return list(dict.fromkeys(values))


def normalize_rule_result(
    claim_id: str,
    raw_result: dict,
    allow_mock: bool
) -> RuleResult:
    """Convert a raw rule output into a validated result."""

    rule_id = raw_result["rule_id"]

    if rule_id not in RULE_WEIGHTS:
        raise ValueError(f"Unknown rule: {rule_id}")

    if raw_result.get("claim_id") != claim_id:
        raise ValueError("Cross-claim rule result")

    status = raw_result.get("status")

    if status not in VALID_RULE_STATUSES:
        raise ValueError(f"Invalid rule status: {status}")

    weight = RULE_WEIGHTS[rule_id]

    is_mock = (
        raw_result.get("is_mock") is True
        or raw_result.get("is_synthetic") is True
    )

    evidence_ids = unique_values(
        raw_result.get("evidence_ids") or []
    )

    source_refs = unique_values(
        raw_result.get("source_refs") or []
    )

    document_ids = unique_values(
        raw_result.get("document_ids") or []
    )

    explanation = raw_result.get("explanation")

    if not explanation:

        if status == "triggered":
            explanation = f"{RULE_NAMES[rule_id]} detected."

        elif status == "not_triggered":
            explanation = (
                f"{RULE_NAMES[rule_id]} not detected."
            )

        else:
            explanation = "Insufficient reliable evidence."

    if is_mock and not allow_mock:

        status = "unknown"

        evidence_ids = []
        source_refs = []
        document_ids = []

        explanation = (
            "Simulated evidence excluded from assessment."
        )

        raw_result = {}

        is_mock = False

    raw_contribution = (
        weight if status == "triggered" else 0.0
    )

    return RuleResult(
        claim_id=claim_id,
        rule_id=rule_id,
        rule_name=RULE_NAMES[rule_id],
        status=status,
        weight=weight,
        raw_contribution=raw_contribution,
        contribution=raw_contribution,
        explanation=explanation,
        evidence_ids=evidence_ids,
        source_refs=source_refs,
        document_ids=document_ids,
        details=raw_result,
        is_mock=is_mock
    )


def apply_correlation_adjustment(
    rule_results: list[RuleResult]
) -> list[dict]:
    """Reduce correlated contributions from shared documents."""

    indexed_results = {
        result.rule_id: result
        for result in rule_results
    }

    first_id, second_id = CORRELATED_RULES

    first = indexed_results[first_id]
    second = indexed_results[second_id]

    if (
        first.status != "triggered"
        or second.status != "triggered"
    ):
        return []

    shared_documents = sorted(
        set(first.document_ids)
        & set(second.document_ids)
    )

    # Do not assume correlation without verified document IDs.
    if not shared_documents:
        return []

    original_contribution = second.contribution

    adjusted_contribution = round(
        original_contribution
        * (1 - CORRELATION_DISCOUNT),
        10
    )

    second.contribution = adjusted_contribution

    return [{
        "adjustment_id": "CORR-R01-R02",
        "rule_ids": [first_id, second_id],
        "adjusted_rule": second_id,
        "shared_document_ids": shared_documents,
        "discount": CORRELATION_DISCOUNT,
        "original_contribution": original_contribution,
        "adjusted_contribution": adjusted_contribution,
        "reduction": round(
            original_contribution - adjusted_contribution,
            10
        ),
        "explanation": (
            "R01 and R02 rely on the same repair document. "
            "The financial rule contribution was reduced "
            "to limit correlated risk accumulation."
        )
    }]


def calculate_risk(
    claim_id: str,
    raw_results: list[dict],
    allow_mock: bool = ALLOW_MOCK_DEFAULT
) -> FraudAssessment:
    """Calculate an explainable rule-based fraud risk score."""

    if not isinstance(claim_id, str) or not claim_id.strip():
        raise ValueError("Invalid claim ID")

    rule_ids = [
        result["rule_id"]
        for result in raw_results
    ]

    if (
        len(rule_ids) != len(RULE_WEIGHTS)
        or set(rule_ids) != set(RULE_WEIGHTS)
    ):
        raise ValueError(
            "Exactly one result per fraud rule is required"
        )

    indexed_results = {
        result["rule_id"]: result
        for result in raw_results
    }

    rule_results = [
        normalize_rule_result(
            claim_id,
            indexed_results[rule_id],
            allow_mock
        )
        for rule_id in RULE_WEIGHTS
    ]

    raw_score = round(
        sum(
            result.raw_contribution
            for result in rule_results
        ),
        10
    )

    adjustments = apply_correlation_adjustment(
        rule_results
    )

    score = round(
        sum(
            result.contribution
            for result in rule_results
        ),
        10
    )

    coverage = round(
        sum(
            result.weight
            for result in rule_results
            if result.status != "unknown"
        ),
        10
    )

    triggered = [
        result
        for result in rule_results
        if result.status == "triggered"
    ]

    unknown_rules = [
        result.rule_id
        for result in rule_results
        if result.status == "unknown"
    ]

    signals = [
        f"{result.rule_id}: {result.explanation}"
        for result in triggered
    ]

    evidence_ids = unique_values(
        evidence_id
        for result in triggered
        for evidence_id in result.evidence_ids
    )

    source_refs = unique_values(
        source_ref
        for result in triggered
        for source_ref in result.source_refs
    )

    review_reasons = []

    if score >= RISK_REVIEW_THRESHOLD:

        review_reasons.append(
            f"Risk score {score:.2f} reached "
            f"the review threshold "
            f"{RISK_REVIEW_THRESHOLD:.2f}."
        )

    if REVIEW_ON_UNKNOWN_RULES and unknown_rules:

        review_reasons.append(
            "Incomplete assessment. Unknown rules: "
            + ", ".join(unknown_rules)
        )

    # Material contradictions may require review even
    # when the aggregate score is below the threshold.
    if triggered:

        review_reasons.append(
            "Potential material inconsistencies detected: "
            + ", ".join(
                result.rule_id
                for result in triggered
            )
        )

    return FraudAssessment(
        claim_id=claim_id,
        scoring_version=SCORING_VERSION,
        raw_score=raw_score,
        score=score,
        assessment_coverage=coverage,
        rule_results=rule_results,
        triggered_rules=[
            result.rule_id
            for result in triggered
        ],
        unknown_rules=unknown_rules,
        signals=signals,
        evidence_ids=evidence_ids,
        source_refs=source_refs,
        adjustments=adjustments,
        review_recommended=bool(review_reasons),
        review_reasons=review_reasons,
        is_mock=any(
            result.is_mock
            for result in rule_results
        )
    )