from src.graph.neo4j_client import Neo4jClient

from src.fraud.models import FraudAssessment
from src.fraud.rule_engine import evaluate_rules
from src.fraud.risk_scoring import calculate_risk
from src.fraud.explanation import attach_explanations

from src.fraud.risk_config import ALLOW_MOCK_DEFAULT


class FraudAgent:
    """Unified graph-based explainable fraud risk agent."""

    def __init__(
        self,
        allow_mock: bool = ALLOW_MOCK_DEFAULT
    ):

        if type(allow_mock) is not bool:
            raise ValueError("allow_mock must be a boolean")

        self.allow_mock = allow_mock

    def evaluate_claim(
        self,
        claim_id: str
    ) -> FraudAssessment:
        """Evaluate a claim already registered in Neo4j."""

        if not isinstance(claim_id, str):
            raise ValueError("Invalid claim ID")

        if not claim_id.strip():
            raise ValueError("Empty claim ID")

        with Neo4jClient() as client:

            # Step 1: Evaluate and enrich fraud rules.
            rule_results = evaluate_rules(
                client,
                claim_id,
                allow_mock=self.allow_mock
            )

            # Step 2: Calculate explainable risk score.
            assessment = calculate_risk(
                claim_id,
                rule_results,
                allow_mock=self.allow_mock
            )

            # Step 3: Attach verified graph paths.
            assessment = attach_explanations(
                client,
                assessment
            )

            # Step 4: Protect against mock leakage.
            if not self.allow_mock and assessment.is_mock:

                raise ValueError(
                    "Mock assessment is not allowed "
                    "in production mode"
                )

        return assessment