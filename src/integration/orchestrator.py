from src.integration.decision_engine import DecisionEngine
import json
from pathlib import Path

from src.integration.evidence_pipeline import EvidencePipeline
from src.graph.graph_builder import build_graph
from src.graph.neo4j_client import Neo4jClient
from src.fraud.fraud_agent import FraudAgent

ROOT = Path(__file__).resolve().parents[2]


class VeriClaimOrchestrator:

    def __init__(self, demo_mode=False):

        if not isinstance(demo_mode, bool):
            raise TypeError("demo_mode must be a boolean")

        self.demo_mode = demo_mode
        self.pipeline = EvidencePipeline()
        self.decision_engine = DecisionEngine()

        self.fraud_agent = FraudAgent(
            allow_mock=self.demo_mode
        )

    def process(self, claim):

        with Neo4jClient() as client:
            info = client.query(
                "CALL db.info() YIELD name RETURN name"
            )

            if info[0]["name"] != "vericlaim-integration":
                raise RuntimeError(
                    "Unexpected Neo4j database"
                )

        store, documents, form_result, validated_claim = (
            self.pipeline.process(
                claim,
                is_synthetic=self.demo_mode,
                return_form_result=True
            )
        )

        build_graph(store)

        assessment = self.fraud_agent.evaluate_claim(
            claim["claim_id"]
        )

        store["fraud"] = assessment.to_evidence_store_fraud()

        self.pipeline.validator.validate_store(store)

        result = {
            "claim_id": claim["claim_id"],
            "execution_mode": (
                "synthetic_demo"
                if self.demo_mode
                else "production"
            ),
            "evidence_store": store,
            "document_results": documents,
            "form_result": form_result,
            "normalized_claim": form_result["normalized_claim"],
            "fraud_assessment": assessment.model_dump(
                mode="json"
            )
        }

        return self.decision_engine.process(validated_claim, result)
