from math import isclose
from types import MappingProxyType


# Provisional rule weights.
# These values are not calibrated on real fraud data.
RULE_WEIGHTS = MappingProxyType({
    "R01": 0.30,
    "R02": 0.25,
    "R03": 0.25,
    "R04": 0.20
})


RULE_NAMES = MappingProxyType({
    "R01": "Temporal inconsistency",
    "R02": "Financial inconsistency",
    "R03": "Visual inconsistency",
    "R04": "Document contradiction"
})


VALID_RULE_STATUSES = frozenset({
    "triggered",
    "not_triggered",
    "unknown"
})


# Financial inconsistency thresholds.
ABSOLUTE_AMOUNT_THRESHOLD = 500.0
RELATIVE_AMOUNT_THRESHOLD = 0.30


# Evidence confidence thresholds.
VISUAL_CONFIDENCE_THRESHOLD = 0.75
DOCUMENT_CONFIDENCE_THRESHOLD = 0.75


# Illustrative review threshold.
RISK_REVIEW_THRESHOLD = 0.50


# Mock evidence must be explicitly enabled.
ALLOW_MOCK_DEFAULT = False

# Provisional correlation adjustment.
# Applied when R01 and R02 rely on the same repair document.
CORRELATED_RULES = ("R01", "R02")

CORRELATION_DISCOUNT = 0.20


# Conservative review policy for incomplete assessments.
REVIEW_ON_UNKNOWN_RULES = True

SCORING_VERSION = "rule-based-v1.0-draft"


def validate_risk_config() -> None:
    """Validate the fraud scoring configuration."""

    if set(RULE_WEIGHTS) != set(RULE_NAMES):
        raise ValueError("Inconsistent rule configuration")

    if not all(
        0 < weight <= 1
        for weight in RULE_WEIGHTS.values()
    ):
        raise ValueError("Invalid rule weights")

    if not isclose(
        sum(RULE_WEIGHTS.values()),
        1.0,
        rel_tol=0.0,
        abs_tol=1e-9
    ):
        raise ValueError("Rule weights must sum to 1.0")

    thresholds = [
        RELATIVE_AMOUNT_THRESHOLD,
        VISUAL_CONFIDENCE_THRESHOLD,
        DOCUMENT_CONFIDENCE_THRESHOLD,
        RISK_REVIEW_THRESHOLD
    ]

    if not all(
        0 <= threshold <= 1
        for threshold in thresholds
    ):
        raise ValueError("Invalid normalized threshold")

    if ABSOLUTE_AMOUNT_THRESHOLD <= 0:
        raise ValueError("Invalid absolute amount threshold")

    if len(set(CORRELATED_RULES)) != 2:
        raise ValueError("Invalid correlated rule pair")

    if not set(CORRELATED_RULES).issubset(RULE_WEIGHTS):
        raise ValueError("Unknown correlated rules")

    if not 0 <= CORRELATION_DISCOUNT <= 1:
        raise ValueError("Invalid correlation discount")

    if type(REVIEW_ON_UNKNOWN_RULES) is not bool:
        raise ValueError("Invalid review policy")
    
validate_risk_config()