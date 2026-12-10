import json
from pathlib import Path

from jsonschema import Draft202012Validator


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_PATH = PROJECT_ROOT / "data/synthetic-dataset"

OUTPUT_PATH = (
    PROJECT_ROOT / "data/generated/evidence-stores"
)

SCHEMA_PATH = (
    PROJECT_ROOT / "contracts/evidence-store.schema.json"
)


def create_evidence(
    evidence_id,
    source_type,
    source_ref,
    claim,
    attributes
):
    """Create a structured synthetic evidence."""

    return {
        "evidence_id": evidence_id,
        "source_type": source_type,
        "source_ref": source_ref,
        "claim": claim,
        "confidence": 1.0,
        "attributes": {
            **attributes,
            "is_synthetic": True
        }
    }


def generate_evidence_store(claim):
    """Generate an EvidenceStore from a synthetic claim."""

    claim_id = claim["claim_id"]
    incident = claim["incident"]

    source = (
        f"data/synthetic-dataset/claims.json"
        f"#{claim_id}"
    )

    evidences = []

    # Declared incident date
    evidences.append(create_evidence(
        "ev-form-incident-date",
        "form",
        source + "/incident/date",
        f"Declared incident date: {incident['date']}",
        {"incident_date": incident["date"]}
    ))

    # Declared incident type
    evidences.append(create_evidence(
        "ev-form-incident-type",
        "form",
        source + "/incident/type",
        f"Declared incident type: {incident['type']}",
        {"incident_type": incident["type"]}
    ))

    # Declared repair amount
    amount = claim["estimated_amount_eur"]

    evidences.append(create_evidence(
        "ev-form-declared-amount",
        "form",
        source + "/estimated_amount_eur",
        f"Declared repair amount: {amount} EUR",
        {"amount_eur": amount}
    ))

    # Extract repair estimate evidence
    for attachment in claim["attachments"]:

        path = (DATA_PATH / attachment).resolve()

        if path.name != "repair-estimate.txt":
            continue

        fields = {}

        for line in path.read_text(
            encoding="utf-8"
        ).splitlines():

            if ":" in line:
                key, value = line.split(":", 1)
                fields[key.strip()] = value.strip()

        estimate_date = fields["Date du devis"]

        value, currency = fields[
            "Montant total TTC"
        ].split()

        if currency != "EUR":
            raise ValueError("Unsupported currency")

        estimate_amount = float(value)

        source_ref = path.relative_to(
            PROJECT_ROOT
        ).as_posix()

        # Repair estimate date
        evidences.append(create_evidence(
            "ev-pdf-estimate-date",
            "pdf",
            source_ref + "#Date du devis",
            f"Repair estimate date: {estimate_date}",
            {"estimate_date": estimate_date}
        ))

        # Repair estimate amount
        evidences.append(create_evidence(
            "ev-pdf-estimate-amount",
            "pdf",
            source_ref + "#Montant total TTC",
            f"Repair estimate amount: {estimate_amount} EUR",
            {"amount_eur": estimate_amount}
        ))

    return {
        "claim_id": claim_id,
        "domain": "auto",
        "evidences": evidences,
        "fraud": {
            "score": 0.0,
            "signals": []
        },
        "consistency": {
            "status": "ambiguous",
            "issues": ["Assessment pending"]
        }
    }


def main():
    """Generate and validate synthetic EvidenceStores."""

    claims = json.loads(
        (DATA_PATH / "claims.json").read_text()
    )

    schema = json.loads(
        SCHEMA_PATH.read_text()
    )

    validator = Draft202012Validator(schema)

    OUTPUT_PATH.mkdir(
        parents=True,
        exist_ok=True
    )

    for claim in claims:

        evidence_store = generate_evidence_store(claim)

        validator.validate(evidence_store)

        ids = [
            e["evidence_id"]
            for e in evidence_store["evidences"]
        ]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate evidence IDs")

        output_file = OUTPUT_PATH / (
            claim["claim_id"] + ".json"
        )

        output_file.write_text(
            json.dumps(
                evidence_store,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        print(
            f"{claim['claim_id']}: "
            f"{len(ids)} evidences - VALID"
        )

    print("EvidenceStore generation completed")


if __name__ == "__main__":
    main()