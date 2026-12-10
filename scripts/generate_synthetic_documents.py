import json
import random

from pathlib import Path
from datetime import date, timedelta

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors

SEED = 42
rng = random.Random(SEED)

ROOT = Path(__file__).resolve().parents[1]

SOURCE_DIR = ROOT / "data/synthetic-dataset"

OUTPUT_DIR = ROOT / "data/documents/synthetic/digital"

GT_DIR = ROOT / "data/documents/ground_truth"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
GT_DIR.mkdir(parents=True, exist_ok=True)

with open(SOURCE_DIR / "claims.json") as f:
    claims = json.load(f)

with open(SOURCE_DIR / "policies.json") as f:
    policies = json.load(f)

policy_lookup = {
    policy["policy_id"]: policy
    for policy in policies
}

ground_truth = []


def create_pdf(filename, title, fields):

    path = OUTPUT_DIR / filename

    pdf = canvas.Canvas(str(path), pagesize=A4)

    width, height = A4

    # Header
    pdf.setFillColor(colors.HexColor("#14253D"))
    pdf.rect(0, height - 110, width, 110, fill=1, stroke=0)

    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 25)
    pdf.drawString(40, height - 45, "VeriClaim")

    pdf.setFont("Helvetica", 13)
    pdf.drawString(40, height - 72, title)

    # Synthetic document warning
    pdf.setFillColor(colors.HexColor("#B45309"))
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(
        40,
        height - 140,
        "SYNTHETIC DOCUMENT - FOR TESTING ONLY"
    )

    y = height - 185

    for label, value in fields.items():

        pdf.setFillColor(colors.HexColor("#475569"))
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(40, y, label)

        pdf.setFillColor(colors.black)
        pdf.setFont("Helvetica", 12)
        pdf.drawString(40, y - 18, str(value))

        pdf.setStrokeColor(colors.HexColor("#E2E8F0"))
        pdf.line(40, y - 30, width - 40, y - 30)

        y -= 55

    pdf.setFont("Helvetica", 9)
    pdf.setFillColor(colors.grey)

    pdf.drawString(
        40, 35,
        "VeriClaim | HackShield 2026 | Synthetic benchmark"
    )

    pdf.save()

    return path


def generate_document(doc_type, index, variant="normal"):

    source_claim = rng.choice(claims)

    source_policy = policy_lookup[
        source_claim["policy_id"]
    ]

    suffix = f"{doc_type}-{index:03d}-{variant}"

    claim_id = f"CLM-DOC-{suffix.upper()}"
    policy_id = f"POL-DOC-{suffix.upper()}"
    document_id = f"DOC-{suffix.upper()}"

    incident_date = date.fromisoformat(
        source_claim["incident"]["date"]
    )

    amount = source_claim["estimated_amount_eur"]

    expected = {
        "document_id": document_id,
        "document_type": doc_type,
        "claim_id": claim_id,
        "policy_id": policy_id
    }

    fields = {
        "Document ID": document_id,
        "Claim ID": claim_id,
        "Policy ID": policy_id
    }

    if doc_type == "repair_estimate":

        title = "Vehicle Repair Estimate"

        fields.update({
            "Issue Date": str(incident_date + timedelta(days=2)),
            "Total Amount": f"{amount:.2f} EUR",
            "Currency": "EUR"
        })

        expected.update({
            "issue_date": str(incident_date + timedelta(days=2)),
            "total_amount": amount,
            "currency": "EUR"
        })

    elif doc_type in ["accident_statement", "accident_report"]:

        title = (
            "Accident Statement"
            if doc_type == "accident_statement"
            else "Accident Report"
        )

        fields.update({
            "Incident Date": str(incident_date),
            "Incident Type": source_claim["incident"]["type"],
            "Description": source_claim["incident"]["description"]
        })

        expected.update({
            "incident_date": str(incident_date),
            "incident_type": source_claim["incident"]["type"],
            "description": source_claim["incident"]["description"]
        })

    elif doc_type == "insurance_policy":

        title = "Motor Insurance Policy"

        fields.update({
            "Product": source_policy["product"],
            "Effective From": source_policy["effective_from"],
            "Effective To": source_policy["effective_to"],
            "Deductible": f'{source_policy["deductible_eur"]} EUR',
            "Coverage": ", ".join(source_policy["coverage"])
        })

        expected.update({
            "product": source_policy["product"],
            "effective_from": source_policy["effective_from"],
            "effective_to": source_policy["effective_to"],
            "deductible_eur": source_policy["deductible_eur"],
            "coverage": source_policy["coverage"]
        })

    missing_fields = []
    contradictions = []

    if variant == "incomplete":

        fields.pop("Total Amount", None)
        expected["total_amount"] = None

        missing_fields.append("total_amount")

    elif variant == "contradictory":

        fields["Declared Amount"] = f"{amount / 2:.2f} EUR"

        expected["declared_amount"] = amount / 2

        contradictions.append({
            "type": "amount_mismatch",
            "fields": ["total_amount", "declared_amount"]
        })

    filename = f"{document_id.lower()}.pdf"

    create_pdf(filename, title, fields)

    ground_truth.append({
        "filename": filename,
        "synthetic": True,
        "variant": variant,
        "source_claim_template": source_claim["claim_id"],
        "expected_fields": expected,
        "missing_fields": missing_fields,
        "contradictions": contradictions
    })


generation_plan = [
    ("repair_estimate", 10, "normal"),
    ("accident_statement", 10, "normal"),
    ("accident_report", 10, "normal"),
    ("insurance_policy", 5, "normal"),
    ("repair_estimate", 5, "incomplete"),
    ("repair_estimate", 5, "contradictory")
]

for doc_type, count, variant in generation_plan:

    for index in range(1, count + 1):

        generate_document(
            doc_type,
            index,
            variant
        )


assert len(ground_truth) == 45

with open(GT_DIR / "digital_ground_truth.json", "w") as f:

    json.dump(
        ground_truth,
        f,
        indent=4,
        ensure_ascii=False
    )

print("Synthetic document generation completed!")

print("Digital PDF documents:", len(ground_truth))
print("Ground truth records:", len(ground_truth))

print("\nOutput directory:", OUTPUT_DIR)
print("Ground truth directory:", GT_DIR)