import json
import tempfile
import fitz

from pathlib import Path

from agents.document_agent import DocumentAgent


agent = DocumentAgent()

records = []

CLAIM_ID = "CLM-DOC-REPAIR_ESTIMATE-001-NORMAL"
POLICY_ID = "POL-DOC-REPAIR_ESTIMATE-001-NORMAL"

NORMAL_PDF = Path(
    "data/documents/synthetic/digital/"
    "doc-repair_estimate-001-normal.pdf"
)

OFFICIAL_TXT = Path(
    "data/sample-claim/repair-estimate.txt"
)


def run_test(name, path, claim_id, policy_id):

    result = agent.process(
        file_path=path,
        expected_claim_id=claim_id,
        expected_policy_id=policy_id
    )

    passed = (
        result["status"] == "needs_human_review"
        and len(result["evidences"]) == 0
    )

    records.append({
        "test": name,
        "passed": passed,
        "status": result["status"],
        "evidence_count": len(result["evidences"]),
        "issues": result["consistency"]["issues"],
        "errors": result["errors"],
        "processing_time_seconds":
            result["processing_time_seconds"]
    })

    print("\n" + "=" * 60)
    print(name.upper())
    print("=" * 60)

    print("Status:", result["status"])
    print("Evidences:", len(result["evidences"]))
    print("Issues:", result["consistency"]["issues"])
    print("Errors:", result["errors"])
    print("Test:", "PASSED" if passed else "FAILED")


with tempfile.TemporaryDirectory() as tmp:

    folder = Path(tmp)

    # Test 1: Missing file
    run_test(
        "Missing file",
        folder / "missing.pdf",
        CLAIM_ID,
        POLICY_ID
    )

    # Test 2: Empty PDF
    empty_pdf = folder / "empty.pdf"
    empty_pdf.touch()

    run_test(
        "Empty PDF",
        empty_pdf,
        CLAIM_ID,
        POLICY_ID
    )

    # Test 3: Corrupted PDF
    corrupted = folder / "corrupted.pdf"

    corrupted.write_bytes(
        b"%PDF-1.7\nInvalid PDF content"
    )

    run_test(
        "Corrupted PDF",
        corrupted,
        CLAIM_ID,
        POLICY_ID
    )

    # Test 4: Unsupported extension
    unsupported = folder / "document.csv"

    unsupported.write_text("field,value\namount,1850")

    run_test(
        "Unsupported file format",
        unsupported,
        CLAIM_ID,
        POLICY_ID
    )

    # Test 5: Unknown document type
    unknown = folder / "unknown.pdf"

    with fitz.open() as doc:

        page = doc.new_page()

        page.insert_text(
            (72, 72),
            "This document contains unrelated information."
        )

        doc.save(unknown)

    run_test(
        "Unknown document type",
        unknown,
        CLAIM_ID,
        POLICY_ID
    )

    # Test 6: Multipage PDF
    multipage = folder / "multipage.pdf"

    with fitz.open() as doc:

        for i in range(2):

            page = doc.new_page()

            page.insert_text(
                (72, 72),
                f"Repair estimate document page {i + 1}"
            )

        doc.save(multipage)

    run_test(
        "Multipage PDF",
        multipage,
        CLAIM_ID,
        POLICY_ID
    )

    # Test 7: Wrong claim ID
    run_test(
        "Wrong claim identity",
        NORMAL_PDF,
        "CLM-INVALID-999",
        POLICY_ID
    )

    # Test 8: Wrong policy ID
    run_test(
        "Wrong policy identity",
        NORMAL_PDF,
        CLAIM_ID,
        "POL-INVALID-999"
    )

    # Test 9: Empty TXT
    empty_txt = folder / "empty.txt"
    empty_txt.touch()

    run_test(
        "Empty TXT",
        empty_txt,
        "CLM-SYN-001",
        "POL-SYN-AUTO-001"
    )

    # Test 10: Unverified TXT attachment
    run_test(
        "Unverified TXT attachment",
        OFFICIAL_TXT,
        "CLM-INVALID-999",
        "POL-INVALID-999"
    )

    # Test 11: Encrypted PDF
    encrypted = folder / "encrypted.pdf"

    with fitz.open() as doc:

        page = doc.new_page()

        page.insert_text(
            (72, 72),
            "Confidential repair estimate"
        )

        doc.save(
            encrypted,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw="owner-test-password",
            user_pw="user-test-password"
        )

    run_test(
        "Password-protected PDF",
        encrypted,
        CLAIM_ID,
        POLICY_ID
    )


passed_count = sum(r["passed"] for r in records)

metrics = {
    "total_tests": len(records),
    "passed": passed_count,
    "failed": len(records) - passed_count,
    "success_rate": passed_count / len(records),
    "tests": records
}

output = Path(
    "results/document/robustness_tests.json"
)

output.write_text(
    json.dumps(metrics, indent=4, ensure_ascii=False)
)

print("\n" + "=" * 60)
print("DOCUMENT AGENT ROBUSTNESS TESTS")
print("=" * 60)

print("Total tests:", len(records))
print("Passed:", passed_count)
print("Failed:", len(records) - passed_count)

print(
    "Success rate:",
    f"{metrics['success_rate']:.2%}"
)

print("Results saved:", output)

assert passed_count == len(records)
