import json

from pathlib import Path

from src.graph.neo4j_client import Neo4jClient

from src.fraud.fraud_agent import FraudAgent


OUTPUT_PATH = Path(
    "results/fraud/development_assessments.json"
)


def main():

    assessments = []
    agent = FraudAgent(allow_mock=True)

    print("VERICLAIM - FRAUD RISK EVALUATION")
    print("=" * 100)
    print("Mode: DEVELOPMENT")
    print("Synthetic and mock evidence: ENABLED")
    print("=" * 100)

    with Neo4jClient() as client:

        claims = client.query(
            """
            MATCH (c:Claim)
            RETURN c.claim_id AS claim_id
            ORDER BY claim_id
            """
        )

        for claim in claims:

            claim_id = claim["claim_id"]

            assessment = agent.evaluate_claim(claim_id)

            assessments.append(
                assessment.model_dump(mode="json")
            )

            print(
                f"{claim_id:<18} | "
                f"Raw: {assessment.raw_score:.2f} | "
                f"Score: {assessment.score:.2f} | "
                f"Coverage: "
                f"{assessment.assessment_coverage:>4.0%} | "
                f"Review: "
                f"{str(assessment.review_recommended):<5}"
            )

            for result in assessment.rule_results:

                print(
                    f"    {result.rule_id} | "
                    f"{result.status:<15} | "
                    f"+{result.contribution:.2f}"
                )

            if assessment.adjustments:

                for adjustment in assessment.adjustments:

                    print(
                        "    Correlation adjustment: "
                        f"-{adjustment['reduction']:.2f}"
                    )

            print("-" * 100)

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output = {
        "evaluation_mode": "development",
        "allow_mock": True,
        "total_claims": len(assessments),
        "assessments": assessments
    }

    OUTPUT_PATH.write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    review_count = sum(
        assessment["review_recommended"]
        for assessment in assessments
    )

    triggered_count = sum(
        bool(assessment["triggered_rules"])
        for assessment in assessments
    )

    print("\nEVALUATION SUMMARY")
    print("=" * 100)

    print(f"Total claims: {len(assessments)}")
    print(f"Claims with signals: {triggered_count}")
    print(f"Review recommended: {review_count}")
    print(f"Results saved to: {OUTPUT_PATH}")

    print("Fraud risk evaluation: COMPLETED")


if __name__ == "__main__":
    main()
