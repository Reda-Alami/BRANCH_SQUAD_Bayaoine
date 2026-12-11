"""Generate the independent VeriClaim evaluation dataset."""

import json
import random
import hashlib

from pathlib import Path
from datetime import date, timedelta
from collections import Counter

from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[2]

DATA = ROOT / "data/evaluation"
EVALUATION = ROOT / "evaluation"

SEED = 42
rng = random.Random(SEED)

GROUPS = {
    "G01": 10,
    "G02": 10,
    "G03": 10,
    "G04": 10,
    "G05": 10,
    "G06A": 4,
    "G06B": 4,
    "G06C": 2
}

POLICIES = [
    "POL-SYN-AUTO-001",
    "POL-SYN-AUTO-002",
    "POL-SYN-AUTO-003"
]

DAMAGE_TYPES = [
    "broken_light",
    "missing_part",
    "dent",
    "tear",
    "puncture",
    "paint_scratch",
    "broken_glass"
]

DESCRIPTIONS = [
    "Lateral impact while parking.",
    "Front collision at an intersection.",
    "Rear impact during slow traffic.",
    "Collision with a stationary vehicle.",
    "Side impact during a parking maneuver."
]


def write_json(path, payload):

    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        json.dumps(
            payload,
            indent=2,
            ensure_ascii=False
        ) + "\n",
        encoding="utf-8"
    )


def create_pdf(path, title, lines):

    pdf = canvas.Canvas(
        str(path),
        invariant=1
    )

    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(50, 780, title)

    pdf.setFont("Helvetica", 12)

    y = 735

    for line in lines:

        pdf.drawString(50, y, line)
        y -= 28

    pdf.save()


def file_hash(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def generate_claim(index, group, variant):

    claim_id = f"CLM-EVAL-{index:04d}"

    workspace = DATA / claim_id
    workspace.mkdir(parents=True, exist_ok=False)

    policy_id = rng.choice(POLICIES)

    incident_date = date(2026, 7, 1) + timedelta(
        days=rng.randint(0, 145)
    )

    estimate_date = incident_date + timedelta(
        days=rng.randint(1, 7)
    )

    statement_date = incident_date

    incident_type = "collision"
    description = rng.choice(DESCRIPTIONS)

    declared_amount = float(
        rng.randrange(1500, 8000, 50)
    )

    estimate_amount = declared_amount

    declared_damage = rng.choice(DAMAGE_TYPES)

    include_estimate = True
    include_currency = True
    include_statement = True

    target_rules = {
        "R01": "not_triggered",
        "R02": "not_triggered",
        "R03": "unknown",
        "R04": "not_triggered"
    }

    contractual_target = "covered"

    rationale = "Consistent dates, amounts and documents."

    visual_fixture_required = False

    # G02: Explicit mechanical failure exclusion.

    if group == "G02":

        policy_id = "POL-SYN-AUTO-004"

        incident_type = "mechanical_failure"

        description = "Engine failure without a collision."

        contractual_target = "not_covered"

        rationale = (
            "Mechanical failure is excluded "
            "from collision coverage under C-02."
        )

    # G03: Missing or incomplete evidence.

    elif group == "G03":

        contractual_target = "undetermined"

        if variant % 3 == 0:

            include_estimate = False

            target_rules["R01"] = "unknown"
            target_rules["R02"] = "unknown"

            rationale = "Repair estimate is missing."

        elif variant % 3 == 1:

            include_currency = False

            target_rules["R01"] = "unknown"
            target_rules["R02"] = "unknown"

            rationale = "Repair estimate currency is missing."

        else:

            include_statement = False

            target_rules["R04"] = "unknown"

            rationale = (
                "Only one comparable accident "
                "document is available."
            )

    # G04: Temporal inconsistency.

    elif group == "G04":

        estimate_date = incident_date - timedelta(
            days=variant + 1
        )

        target_rules["R01"] = "triggered"

        contractual_target = "undetermined"

        rationale = (
            "The repair estimate predates "
            "the declared accident."
        )

    # G05: Financial inconsistency.
    # Use gaps comfortably above both thresholds.

    elif group == "G05":

        estimate_amount = declared_amount

        declared_amount = estimate_amount * (
            2.0 + 0.1 * (variant % 5)
        )

        declared_amount = round(declared_amount, 2)

        target_rules["R02"] = "triggered"

        contractual_target = "undetermined"

        rationale = (
            "The declared amount differs materially "
            "from the documented repair estimate."
        )

    # G06A: Reserved visual contradiction cases.
    # No artificial visual evidence in the raw dataset.

    elif group == "G06A":

        declared_damage = "dent"

        visual_fixture_required = True

        rationale = (
            "Reserved for controlled visual evaluation. "
            "Visual contradiction is not yet observable "
            "from the raw attachments."
        )

    # G06B: Contradictory document dates.

    elif group == "G06B":

        statement_date = incident_date + timedelta(
            days=variant + 1
        )

        target_rules["R04"] = "triggered"

        contractual_target = "undetermined"

        rationale = (
            "The accident report and statement "
            "contain contradictory incident dates."
        )

    # G06C: Multiple contradiction signals.

    elif group == "G06C":

        estimate_date = incident_date - timedelta(
            days=variant + 3
        )

        declared_amount = estimate_amount * 3

        statement_date = incident_date + timedelta(
            days=variant + 2
        )

        target_rules["R01"] = "triggered"
        target_rules["R02"] = "triggered"
        target_rules["R04"] = "triggered"

        contractual_target = "undetermined"

        rationale = (
            "Multiple temporal, financial and "
            "document contradictions."
        )

    common = [
        f"Claim ID: {claim_id}",
        f"Policy ID: {policy_id}"
    ]

    create_pdf(
        workspace / "report.pdf",
        "ACCIDENT REPORT",
        [
            f"Document ID: DOC-{claim_id}-REPORT",
            *common,
            f"Incident Date: {incident_date.isoformat()}",
            f"Incident Type: {incident_type}",
            f"Description: {description}"
        ]
    )

    attachments = ["report.pdf"]

    if include_statement:

        create_pdf(
            workspace / "statement.pdf",
            "ACCIDENT STATEMENT",
            [
                f"Document ID: DOC-{claim_id}-STATEMENT",
                *common,
                f"Incident Date: {statement_date.isoformat()}",
                f"Incident Type: {incident_type}",
                f"Description: {description}"
            ]
        )

        attachments.append("statement.pdf")

    if include_estimate:

        lines = [
            f"Document ID: DOC-{claim_id}-ESTIMATE",
            *common,
            f"Issue Date: {estimate_date.isoformat()}",
            f"Total Amount: {estimate_amount:.2f} EUR"
        ]

        if include_currency:
            lines.append("Currency: EUR")

        create_pdf(
            workspace / "estimate.pdf",
            "REPAIR ESTIMATE",
            lines
        )

        attachments.append("estimate.pdf")

    claim = {
        "claim_id": claim_id,
        "policy_id": policy_id,
        "domain": "auto",
        "incident": {
            "date": incident_date.isoformat(),
            "type": incident_type,
            "description": description
        },
        "estimated_amount_eur": declared_amount,
        "declared_damage_types": [declared_damage],
        "declaration_exhaustive": True,
        "attachments": attachments,
        "reported_by": "policyholder"
    }

    claim_path = workspace / "claim.json"

    write_json(claim_path, claim)

    manifest = {
        "claim_id": claim_id,
        "source_ref": claim_path.relative_to(ROOT).as_posix(),
        "is_synthetic": True,
        "files": {
            path.name: file_hash(path)
            for path in sorted(workspace.iterdir())
            if path.is_file()
        }
    }

    triggered = [
        rule for rule, status in target_rules.items()
        if status == "triggered"
    ]

    unknown = [
        rule for rule, status in target_rules.items()
        if status == "unknown"
    ]

    # Conservative routing target for the raw dataset.
    # R03 is not assessable without verified visual evidence.

    expected_route = (
        "fraud_review" if triggered
        else "human_review" if unknown
        else "automatic"
    )

    ground_truth = {
        "claim_id": claim_id,
        "group": group,
        "contractual_target": contractual_target,
        "expected_route": expected_route,
        "expected_rule_statuses": target_rules,
        "expected_triggered_rules": triggered,
        "expected_unknown_rules": unknown,
        "required_contradiction_clause": (
            "C-04" if triggered else None
        ),
        "visual_fixture_required": visual_fixture_required,
        "controlled_visual_target": (
            "triggered" if visual_fixture_required
            else None
        ),
        "annotation_rationale": rationale
    }

    return manifest, ground_truth


def main():

    DATA.mkdir(parents=True, exist_ok=True)

    manifest_path = (
        EVALUATION / "datasets/manifest.json"
    )

    truth_path = (
        EVALUATION / "ground_truth/expected.json"
    )

    if (
        any(DATA.iterdir())
        or manifest_path.exists()
        or truth_path.exists()
    ):

        raise RuntimeError(
            "Evaluation dataset already exists. "
            "Refusing to overwrite existing files."
        )

    scenarios = [
        (group, variant)
        for group, count in GROUPS.items()
        for variant in range(count)
    ]

    rng.shuffle(scenarios)

    manifest = []
    ground_truth = []

    for index, (group, variant) in enumerate(
        scenarios, start=1
    ):

        entry, target = generate_claim(
            index, group, variant
        )

        manifest.append(entry)
        ground_truth.append(target)

    assert len(manifest) == 60
    assert len(ground_truth) == 60

    assert len({
        item["claim_id"]
        for item in manifest
    }) == 60

    write_json(
        manifest_path,
        {
            "dataset_version": "1.0",
            "seed": SEED,
            "total_claims": len(manifest),
            "claims": manifest
        }
    )

    write_json(
        truth_path,
        {
            "dataset_version": "1.0",
            "annotation_status": "pending_review",
            "total_claims": len(ground_truth),
            "claims": ground_truth
        }
    )

    print("=" * 65)
    print("VERICLAIM INDEPENDENT DATASET")
    print("=" * 65)

    print("Random seed:", SEED)
    print("Total claims:", len(manifest))

    print("\nGROUP DISTRIBUTION:")

    for group, count in sorted(
        Counter(
            item["group"] for item in ground_truth
        ).items()
    ):

        print(group, ":", count)

    print("\nFILES:")

    print("JSON claims:", len(list(DATA.rglob("claim.json"))))
    print("PDF documents:", len(list(DATA.rglob("*.pdf"))))

    print("\nExpected routing:")

    print(dict(Counter(
        item["expected_route"]
        for item in ground_truth
    )))

    print("\nGround truth status: PENDING REVIEW")
    print("No inference executed.")
    print("No Neo4j connection opened.")

    print("\nDATASET GENERATION: SUCCESS")


if __name__ == "__main__":
    main()
