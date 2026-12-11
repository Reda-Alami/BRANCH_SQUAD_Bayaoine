import json
import uuid
import sys

from pathlib import Path
from datetime import date

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors

ROOT = Path(__file__).resolve().parents[1]

claim_id = (
    sys.argv[1] if len(sys.argv) > 1
    else "CLM-NEW-5D8DDF55376B4D579C931F9EFD309678"
)

claim_path = ROOT / "data/claims" / claim_id / "claim.json"

assert claim_path.is_file(), "Claim not found"

claim = json.loads(claim_path.read_text())

assert claim["claim_id"] == claim_id
assert claim["policy_context"] == "synthetic_demo"

policy_id = claim["policy_id"]
incident_date = date.fromisoformat(claim["incident"]["date"])
issue_date = date.today()

assert issue_date >= incident_date

document_id = "DOC-DEMO-" + uuid.uuid4().hex[:12].upper()

output = Path.home() / "Desktop" / "vericlaim-demo-estimate.pdf"

fields = {
    "Document ID": document_id,
    "Claim ID": claim_id,
    "Policy ID": policy_id,
    "Issue Date": issue_date.isoformat(),
    "Total Amount": "1850.00 EUR",
    "Currency": "EUR"
}

pdf = canvas.Canvas(str(output), pagesize=A4)

width, height = A4

pdf.setTitle("VeriClaim - Synthetic Repair Estimate")

pdf.setFillColor(colors.HexColor("#14253D"))
pdf.rect(0, height - 110, width, 110, fill=1, stroke=0)

pdf.setFillColor(colors.white)
pdf.setFont("Helvetica-Bold", 25)
pdf.drawString(40, height - 45, "VeriClaim")

pdf.setFont("Helvetica", 13)
pdf.drawString(40, height - 72, "Vehicle Repair Estimate")

pdf.setFillColor(colors.HexColor("#B45309"))
pdf.setFont("Helvetica-Bold", 10)
pdf.drawString(
    40, height - 140,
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
    "VeriClaim | HackShield 2026 | Synthetic demonstration"
)

pdf.save()

print("=" * 65)
print("VERICLAIM - DEMO REPAIR ESTIMATE")
print("=" * 65)

for label, value in fields.items():
    print(f"{label}: {value}")

print("\nDeclared amount:", claim["estimated_amount_eur"])
print("Repair estimate:", 1850.0)
print("Difference:", claim["estimated_amount_eur"] - 1850)
print("\n[OK] PDF generated:", output)
print("=" * 65)
