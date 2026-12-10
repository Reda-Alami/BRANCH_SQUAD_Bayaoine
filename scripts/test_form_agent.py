"""Integration tests for the VeriClaim Form Agent."""

import json
import sys

from pathlib import Path
from copy import deepcopy

from jsonschema import Draft202012Validator


PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from agents.form_agent import FormAgent


OUTPUT_DIR = PROJECT_ROOT / "results/form"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def main():

    agent = FormAgent()

    schema = json.loads(
        (
            PROJECT_ROOT
            / "contracts/evidence-store.schema.json"
        ).read_text()
    )

    schema_validator = Draft202012Validator(schema)

    sample = json.loads(
        (
            PROJECT_ROOT
            / "data/sample-claim/claim.json"
        ).read_text()
    )

    synthetic_claims = json.loads(
        (
            PROJECT_ROOT
            / "data/synthetic-dataset/claims.json"
        ).read_text()
    )

    cases = [
        (
            sample,
            "data/sample-claim/claim.json",
            "needs_human_review",
            9
        )
    ]

    cases.extend([
        (
            claim,
            f"data/synthetic-dataset/claims.json#/{index}",
            "success",
            6
        )
        for index, claim in enumerate(synthetic_claims)
    ])

    results = []

    passed = 0

    total_evidences = 0

    print("=" * 65)

    print("FORM AGENT INTEGRATION TEST")

    print("=" * 65)

    for claim, source, expected_status, expected_count in cases:

        original = deepcopy(claim)

        result = agent.process(
            claim_data=claim,
            source_ref=source,
            is_synthetic=True
        )

        evidences = result["evidences"]

        assert result["agent"] == "form_agent"

        assert result["claim_id"] == claim["claim_id"]

        assert result["identity_valid"]

        assert result["status"] == expected_status

        assert len(evidences) == expected_count

        assert not result["errors"]

        assert original == claim

        assert len({
            e["evidence_id"]
            for e in evidences
        }) == len(evidences)

        # Temporary EvidenceStore used only for schema testing.
        # The actual fraud score belongs to the orchestrator.

        evidence_store = {
            "claim_id": result["claim_id"],

            "domain": result["domain"],

            "evidences": evidences,

            "fraud": {
                "score": 0.0,
                "signals": []
            },

            "consistency": result["consistency"]
        }

        schema_validator.validate(evidence_store)

        # Verify compatibility with Neo4j business facts.

        evidence_map = {
            evidence["evidence_id"]: evidence
            for evidence in evidences
        }

        assert (
            evidence_map[
                "ev-form-incident-date"
            ]["attributes"]["incident_date"]
            == claim["incident"]["date"]
        )

        assert (
            evidence_map[
                "ev-form-declared-amount"
            ]["attributes"]["amount_eur"]
            == result["normalized_claim"][
                "estimated_amount_eur"
            ]
        )

        if "type" in claim["incident"]:

            assert (
                evidence_map[
                    "ev-form-incident-type"
                ]["attributes"]["incident_type"]
                == claim["incident"]["type"]
            )

        else:

            assert (
                "ev-form-incident-type"
                not in evidence_map
            )

        # Verify deterministic evidence generation.

        repeated = agent.process(
            claim_data=claim,
            source_ref=source,
            is_synthetic=True
        )

        assert (
            repeated["evidences"]
            == evidences
        )

        print("\nClaim:", result["claim_id"])

        print("Status:", result["status"])

        print(
            "Consistency:",
            result["consistency"]["status"]
        )

        print("Evidences:", len(evidences))

        print("Schema validation: PASSED")

        print("Business facts mapping: PASSED")

        print("Deterministic output: PASSED")

        print(
            "Processing time:",
            round(
                result["processing_time_seconds"]
                * 1000,
                3
            ),
            "ms"
        )

        print("Test: PASSED")

        total_evidences += len(evidences)

        passed += 1

        results.append(result)

    output = {
        "total_cases": len(cases),

        "passed": passed,

        "failed": len(cases) - passed,

        "total_evidences": total_evidences,

        "results": results
    }

    output_path = (
        OUTPUT_DIR
        / "form_agent_integration_results.json"
    )

    output_path.write_text(
        json.dumps(
            output,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)

    print(
        f"FORM AGENT INTEGRATION: "
        f"{passed}/{len(cases)} PASSED"
    )

    print("Total evidences:", total_evidences)

    print("Results:", output_path)

    print("=" * 65)


if __name__ == "__main__":

    main()
