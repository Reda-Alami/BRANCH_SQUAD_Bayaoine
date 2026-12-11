from math import isclose
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from src.fraud.risk_config import (
    RULE_WEIGHTS,
    SCORING_VERSION
)


RuleStatus = Literal[
    "triggered",
    "not_triggered",
    "unknown"
]


RuleID = Literal[
    "R01",
    "R02",
    "R03",
    "R04"
]


class RuleResult(BaseModel):
    """Represent the validated result of a fraud rule."""

    claim_id: str = Field(min_length=1)

    rule_id: RuleID

    rule_name: str = Field(min_length=1)

    status: RuleStatus

    weight: float = Field(gt=0, le=1)

    raw_contribution: float = Field(default=0.0, ge=0, le=1)

    contribution: float = Field(default=0.0, ge=0, le=1)

    explanation: str = Field(min_length=1)

    evidence_ids: list[str] = Field(default_factory=list)

    source_refs: list[str] = Field(default_factory=list)

    document_ids: list[str] = Field(default_factory=list)

    graph_paths: list[dict[str, Any]] = Field(
        default_factory=list
    )

    details: dict[str, Any] = Field(default_factory=dict)

    is_mock: bool = False

    @model_validator(mode="after")
    def validate_rule_result(self):

        expected_weight = RULE_WEIGHTS[self.rule_id]

        if not isclose(
            self.weight,
            expected_weight,
            abs_tol=1e-9
        ):
            raise ValueError("Invalid rule weight")

        if self.status == "triggered":

            if not self.evidence_ids or not self.source_refs:
                raise ValueError(
                    "Triggered rules require supporting evidence"
                )

            if not isclose(
                self.raw_contribution,
                self.weight,
                abs_tol=1e-9
            ):
                raise ValueError(
                    "Invalid raw contribution"
                )

        else:

            if self.raw_contribution != 0:
                raise ValueError(
                    "Inactive rules cannot contribute to risk"
                )

        if self.contribution > self.raw_contribution:
            raise ValueError(
                "Adjusted contribution exceeds raw contribution"
            )

        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate evidence references")

        return self


class FraudAssessment(BaseModel):
    """Represent a complete explainable fraud risk assessment."""

    claim_id: str = Field(min_length=1)

    scoring_version: str = SCORING_VERSION

    raw_score: float = Field(ge=0, le=1)

    score: float = Field(ge=0, le=1)

    assessment_coverage: float = Field(ge=0, le=1)

    rule_results: list[RuleResult]

    triggered_rules: list[RuleID] = Field(
        default_factory=list
    )

    unknown_rules: list[RuleID] = Field(
        default_factory=list
    )

    signals: list[str] = Field(default_factory=list)

    evidence_ids: list[str] = Field(default_factory=list)

    source_refs: list[str] = Field(default_factory=list)

    adjustments: list[dict[str, Any]] = Field(
        default_factory=list
    )

    review_recommended: bool

    review_reasons: list[str] = Field(default_factory=list)

    is_mock: bool = False

    @model_validator(mode="after")
    def validate_assessment(self):

        rule_ids = [
            result.rule_id
            for result in self.rule_results
        ]

        if (
            len(rule_ids) != len(RULE_WEIGHTS)
            or set(rule_ids) != set(RULE_WEIGHTS)
        ):
            raise ValueError(
                "Assessment requires exactly one result per rule"
            )

        if any(
            result.claim_id != self.claim_id
            for result in self.rule_results
        ):
            raise ValueError(
                "Cross-claim rule results are not allowed"
            )

        expected_raw_score = sum(
            result.raw_contribution
            for result in self.rule_results
        )

        expected_score = sum(
            result.contribution
            for result in self.rule_results
        )

        expected_coverage = sum(
            result.weight
            for result in self.rule_results
            if result.status != "unknown"
        )

        if not isclose(
            self.raw_score,
            expected_raw_score,
            abs_tol=1e-9
        ):
            raise ValueError("Inconsistent raw score")

        if not isclose(
            self.score,
            expected_score,
            abs_tol=1e-9
        ):
            raise ValueError("Inconsistent adjusted score")

        if not isclose(
            self.assessment_coverage,
            expected_coverage,
            abs_tol=1e-9
        ):
            raise ValueError("Inconsistent assessment coverage")

        expected_triggered = {
            result.rule_id
            for result in self.rule_results
            if result.status == "triggered"
        }

        expected_unknown = {
            result.rule_id
            for result in self.rule_results
            if result.status == "unknown"
        }

        if set(self.triggered_rules) != expected_triggered:
            raise ValueError("Inconsistent triggered rules")

        if set(self.unknown_rules) != expected_unknown:
            raise ValueError("Inconsistent unknown rules")

        if any(
            result.is_mock
            for result in self.rule_results
        ) and not self.is_mock:
            raise ValueError(
                "Mock assessment must be explicitly identified"
            )

        if self.review_recommended and not self.review_reasons:
            raise ValueError(
                "Review recommendation requires an explanation"
            )

        return self

    def to_evidence_store_fraud(self) -> dict:
        """Export the official EvidenceStore fraud structure."""

        return {
            "score": self.score,
            "signals": self.signals
        }