from src.integration.decision_engine import DecisionEngine
import json
from pathlib import Path

from src.integration.evidence_pipeline import EvidencePipeline
from src.graph.graph_builder import build_graph
from src.graph.decision_graph import persist_decision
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

    def process(self, claim, source_ref=None):

        dynamic = claim.get("claim_origin") == "user_created"

        if dynamic:
            expected_source = (
                f"data/claims/{claim['claim_id']}/claim.json"
            )

            if source_ref != expected_source:
                raise ValueError("Invalid dynamic claim source")

            if self.demo_mode:
                raise ValueError("Dynamic claims require non-mock analysis")

            source_file = (ROOT / source_ref).resolve()
            claims_root = (ROOT / "data/claims").resolve()

            if not source_file.is_relative_to(claims_root):
                raise ValueError("Invalid claim path")

            if json.loads(source_file.read_text()) != claim:
                raise ValueError("Claim source mismatch")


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
                source_ref=source_ref,
                is_synthetic=self.demo_mode,
                return_form_result=True
            )
        )

        build_graph(
            store,
            dynamic_claim=validated_claim if dynamic else None
        )

        assessment = self.fraud_agent.evaluate_claim(
            claim["claim_id"]
        )

        store["fraud"] = assessment.to_evidence_store_fraud()

        self.pipeline.validator.validate_store(store)

        result = {
            "claim_id": claim["claim_id"],
            "execution_mode": (
                "user_created_demo" if dynamic
                else "synthetic_demo" if self.demo_mode
                else "non_mock_analysis"
            ),
            "evidence_store": store,
            "document_results": documents,
            "form_result": form_result,
            "normalized_claim": form_result["normalized_claim"],
            "fraud_assessment": assessment.model_dump(
                mode="json"
            )
        }

        final_result = self.decision_engine.process(
            validated_claim, result
        )

        persist_decision(final_result)

        return final_result
