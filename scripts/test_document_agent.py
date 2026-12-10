import json

from pathlib import Path

from agents.document_agent import DocumentAgent


agent = DocumentAgent()

ROOT = Path("data/documents/synthetic")

DIGITAL = ROOT / "digital"

SCANNED = ROOT / "scanned"


def make_case(
    name,
    folder,
    filename,
    identifier,
    expected_status,
    expected_consistency
):

    return {
        "name": name,

        "path": folder / filename,

        "claim_id": f"CLM-DOC-{identifier}",

        "policy_id": f"POL-DOC-{identifier}",

        "expected_status": expected_status,

        "expected_consistency": expected_consistency
    }


cases = [

    make_case(
        "Normal digital PDF",
        DIGITAL,
        "doc-repair_estimate-001-normal.pdf",
        "REPAIR_ESTIMATE-001-NORMAL",
        "success",
        "consistent"
    ),

    make_case(
        "High quality scanned PDF",
        SCANNED,
        "doc-repair_estimate-001-normal-scanned.pdf",
        "REPAIR_ESTIMATE-001-NORMAL",
        "success",
        "consistent"
    ),

    make_case(
        "Medium quality scanned PDF",
        SCANNED,
        "doc-repair_estimate-004-normal-scanned.pdf",
        "REPAIR_ESTIMATE-004-NORMAL",
        "success",
        "consistent"
    ),

    make_case(
        "Low quality scanned PDF",
        SCANNED,
        "doc-repair_estimate-005-normal-scanned.pdf",
        "REPAIR_ESTIMATE-005-NORMAL",
        "needs_human_review",
        "ambiguous"
    ),

    make_case(
        "Incomplete PDF",
        DIGITAL,
        "doc-repair_estimate-001-incomplete.pdf",
        "REPAIR_ESTIMATE-001-INCOMPLETE",
        "needs_human_review",
        "ambiguous"
    ),

    make_case(
        "Contradictory PDF",
        DIGITAL,
        "doc-repair_estimate-001-contradictory.pdf",
        "REPAIR_ESTIMATE-001-CONTRADICTORY",
        "needs_human_review",
        "inconsistent"
    ),

    make_case(
        "Wrong claim association",
        DIGITAL,
        "doc-repair_estimate-001-normal.pdf",
        "WRONG-CLAIM",
        "needs_human_review",
        "inconsistent"
    ),

    make_case(
        "Missing PDF",
        DIGITAL,
        "nonexistent-document.pdf",
        "REPAIR_ESTIMATE-001-NORMAL",
        "needs_human_review",
        "ambiguous"
    )
]


records = []

for case in cases:

    result = agent.process(
        file_path=case["path"],

        expected_claim_id=case["claim_id"],

        expected_policy_id=case["policy_id"]
    )

    passed = (
        result["status"] == case["expected_status"]

        and result["consistency"]["status"]
        == case["expected_consistency"]
    )

    for evidence in result["evidences"]:

        agent.evidence_builder.validate_evidence(
            evidence
        )

    if not result["ownership_verified"]:

        assert not result["evidences"]

    records.append({
        "test_case": case["name"],
        "passed": passed,
        "result": result
    })

    print("\n" + "=" * 65)

    print(case["name"].upper())

    print("=" * 65)

    print("Status:", result["status"])

    print(
        "Consistency:",
        result["consistency"]["status"]
    )

    print(
        "Ownership verified:",
        result["ownership_verified"]
    )

    print("Evidences:", len(result["evidences"]))

    print(
        "Issues:",
        result["consistency"]["issues"]
    )

    print(
        "Processing time:",
        result["processing_time_seconds"]
    )

    print(
        "Test:",
        "PASSED" if passed else "FAILED"
    )


passed_count = sum(
    record["passed"]
    for record in records
)

output_path = Path(
    "results/document/document_agent_tests.json"
)

output_path.write_text(
    json.dumps(
        records,
        indent=4,
        ensure_ascii=False
    )
)


print("\n" + "=" * 65)

print("DOCUMENT AGENT INTEGRATION TESTS")

print("=" * 65)

print("Total tests:", len(records))

print("Passed:", passed_count)

print("Failed:", len(records) - passed_count)

print(
    "Success rate:",
    f"{passed_count / len(records):.2%}"
)

print("Results saved:", output_path)

assert passed_count == len(records)