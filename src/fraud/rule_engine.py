from pathlib import Path

from src.graph.neo4j_client import Neo4jClient

from src.fraud.visual_rule import evaluate_visual_rule
from src.fraud.document_rule import evaluate_document_rule
from src.fraud.rule_enrichment import enrich_rule_result

from src.fraud.risk_config import (
    RULE_NAMES,
    ABSOLUTE_AMOUNT_THRESHOLD,
    RELATIVE_AMOUNT_THRESHOLD,
    VISUAL_CONFIDENCE_THRESHOLD,
    DOCUMENT_CONFIDENCE_THRESHOLD,
    ALLOW_MOCK_DEFAULT
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]

QUERIES_PATH = (
    PROJECT_ROOT
    / "src"
    / "graph"
    / "fraud_queries.cypher"
)


def load_fraud_queries() -> dict:
    """Load the four fraud queries."""

    content = QUERIES_PATH.read_text(
        encoding="utf-8"
    )

    queries = [
        query.strip()
        for query in content.split(";")
        if query.strip()
    ]

    if len(queries) != 4:
        raise ValueError(
            "Exactly four fraud queries are required"
        )

    return {
        "R01": queries[0],
        "R02": queries[1],
        "R03": queries[2],
        "R04": queries[3]
    }


def unknown_result(
    claim_id: str,
    rule_id: str,
    explanation: str
) -> dict:
    """Create an unknown rule result."""

    return {
        "claim_id": claim_id,
        "rule_id": rule_id,
        "rule_name": RULE_NAMES[rule_id],
        "status": "unknown",
        "explanation": explanation,
        "evidence_ids": [],
        "source_refs": [],
        "document_ids": [],
        "is_mock": False
    }


def explain_temporal_result(result: dict) -> dict:
    """Explain the temporal inconsistency result."""

    status = result["status"]

    if status == "triggered":

        days = result["days_before_incident"]

        result["explanation"] = (
            f"The repair estimate predates the declared "
            f"incident by {days} day(s). "
            f"Estimate date: {result['estimate_date']}. "
            f"Incident date: {result['incident_date']}."
        )

    elif status == "not_triggered":

        result["explanation"] = (
            "The repair estimate does not predate "
            "the declared incident."
        )

    else:

        result["explanation"] = (
            "Insufficient temporal evidence."
        )

    return result


def explain_financial_result(result: dict) -> dict:
    """Explain the financial inconsistency result."""

    status = result["status"]

    if status == "triggered":

        declared = result["declared_amount"]
        estimate = result["estimate_amount"]
        gap = result["absolute_gap"]
        relative_gap = result["relative_gap_pct"]

        result["explanation"] = (
            f"Declared amount: EUR {declared:,.2f}. "
            f"Documented estimate: EUR {estimate:,.2f}. "
            f"Absolute difference: EUR {gap:,.2f}. "
            f"Relative difference: {relative_gap:.2f}%."
        )

    elif status == "not_triggered":

        result["explanation"] = (
            "The amount discrepancy does not exceed "
            "the configured financial thresholds."
        )

    else:

        result["explanation"] = (
            "Insufficient financial evidence."
        )

    return result


def evaluate_rules(
    client: Neo4jClient,
    claim_id: str,
    allow_mock: bool = ALLOW_MOCK_DEFAULT
) -> list[dict]:
    """Evaluate and enrich all four fraud rules."""

    claim_rows = client.query(
        """
        MATCH (c:Claim {claim_id: $claim_id})
        RETURN c.claim_id AS claim_id
        """,
        {"claim_id": claim_id}
    )

    if len(claim_rows) != 1:
        raise ValueError(
            f"Claim not found: {claim_id}"
        )

    queries = load_fraud_queries()

    results = []

    for rule_id, query in queries.items():

        parameters = {
            "claim_id": claim_id
        }

        if rule_id == "R02":

            parameters.update({
                "absolute_threshold":
                    ABSOLUTE_AMOUNT_THRESHOLD,

                "relative_threshold":
                    RELATIVE_AMOUNT_THRESHOLD
            })

        rows = client.query(
            query,
            parameters
        )

        # Multiple candidate rows require further
        # disambiguation before a rule can be scored.
        if len(rows) != 1:

            raw_result = unknown_result(
                claim_id,
                rule_id,
                "Missing or ambiguous rule query results."
            )

        else:

            graph_result = rows[0]

            if (
                graph_result.get("claim_id") != claim_id
                or graph_result.get("rule_id") != rule_id
            ):
                raise ValueError(
                    "Unexpected rule query result"
                )

            if rule_id == "R01":

                raw_result = explain_temporal_result(
                    graph_result
                )

            elif rule_id == "R02":

                raw_result = explain_financial_result(
                    graph_result
                )

            elif rule_id == "R03":

                raw_result = evaluate_visual_rule(
                    graph_result,
                    confidence_threshold=(
                        VISUAL_CONFIDENCE_THRESHOLD
                    ),
                    allow_mock=allow_mock
                )

            elif rule_id == "R04":

                raw_result = evaluate_document_rule(
                    graph_result,
                    confidence_threshold=(
                        DOCUMENT_CONFIDENCE_THRESHOLD
                    ),
                    allow_mock=allow_mock
                )

        enriched_result = enrich_rule_result(
            client,
            claim_id,
            raw_result
        )

        results.append(enriched_result)

    return results