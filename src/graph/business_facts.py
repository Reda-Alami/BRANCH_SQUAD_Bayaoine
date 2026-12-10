"""Synchronize business properties from current evidence."""

from datetime import date
from math import isfinite


FACT_MAPPING = {
    "ev-form-incident-date": (
        "form", "incident_date", "incident_date"
    ),
    "ev-form-incident-type": (
        "form", "incident_type", "incident_type"
    ),
    "ev-form-declared-amount": (
        "form", "amount_eur", "declared_amount"
    ),
    "ev-pdf-estimate-date": (
        "pdf", "estimate_date", "estimate_date"
    ),
    "ev-pdf-estimate-amount": (
        "pdf", "amount_eur", "estimate_amount"
    )
}


def prepare_business_facts(evidence_store: dict) -> dict:
    """Validate current business facts before graph writes."""

    facts = {}

    for evidence in evidence_store["evidences"]:

        evidence_id = evidence["evidence_id"]

        if evidence_id not in FACT_MAPPING:
            continue

        source_type, attribute, fact_name = (
            FACT_MAPPING[evidence_id]
        )

        if evidence["source_type"] != source_type:
            raise ValueError(
                f"Invalid source type for {evidence_id}"
            )

        value = evidence.get(
            "attributes", {}
        ).get(attribute)

        if fact_name in (
            "incident_date", "estimate_date"
        ):

            if not isinstance(value, str):
                raise ValueError(
                    f"Invalid date for {evidence_id}"
                )

            try:
                normalized = date.fromisoformat(
                    value
                ).isoformat()

                if normalized != value:
                    raise ValueError("Non ISO date")

                value = normalized

            except ValueError as exc:
                raise ValueError(
                    f"Invalid date for {evidence_id}"
                ) from exc

        elif fact_name in (
            "declared_amount", "estimate_amount"
        ):

            if (
                type(value) not in (int, float)
                or not isfinite(value)
                or value < 0
            ):
                raise ValueError(
                    f"Invalid amount for {evidence_id}"
                )

            value = float(value)

        elif fact_name == "incident_type":

            if (
                not isinstance(value, str)
                or not value.strip()
            ):
                raise ValueError("Invalid incident type")

            value = value.strip()

        facts[fact_name] = value

    return facts


def synchronize_business_facts(
    client,
    claim_id: str,
    facts: dict
) -> None:
    """Update business properties from active evidence."""

    # Update declared repair amount.
    if "declared_amount" in facts:

        client.query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:SUPPORTED_BY]->(e:Evidence)

            WHERE e.claim_id = c.claim_id
              AND e.source_type = 'form'
              AND e.evidence_id =
                  'ev-form-declared-amount'

            SET c.estimated_amount_eur = $value

        """, {
            "claim_id": claim_id,
            "value": facts["declared_amount"]
        })

    # Update incident properties.
    incident_queries = {
        "incident_date": (
            "ev-form-incident-date",
            "SET target.date = date($value)"
        ),
        "incident_type": (
            "ev-form-incident-type",
            "SET target.type = $value"
        )
    }

    for fact_name, config in incident_queries.items():

        if fact_name not in facts:
            continue

        evidence_id, update_clause = config

        query = """
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:SUPPORTED_BY]->(e:Evidence)
                  -[:DESCRIBES]->(i:Incident)

            WHERE e.claim_id = c.claim_id
              AND i.claim_id = c.claim_id
              AND e.source_type = 'form'
              AND e.evidence_id = $evidence_id
              AND (c)-[:REPORTS]->(i)

            WITH collect(DISTINCT i) AS targets

            WHERE size(targets) = 1

            WITH head(targets) AS target
        """ + update_clause

        client.query(query, {
            "claim_id": claim_id,
            "evidence_id": evidence_id,
            "value": facts[fact_name]
        })

    # Update repair estimate properties.
    estimate_queries = {
        "estimate_date": (
            "ev-pdf-estimate-date",
            "SET target.date = date($value)"
        ),
        "estimate_amount": (
            "ev-pdf-estimate-amount",
            "SET target.amount_eur = $value"
        )
    }

    for fact_name, config in estimate_queries.items():

        if fact_name not in facts:
            continue

        evidence_id, update_clause = config

        query = """
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:SUPPORTED_BY]->(e:Evidence)
                  -[:DESCRIBES]->(r:RepairEstimate)

            MATCH (e)-[:SOURCE]->(d:Document)
                     -[:CONTAINS]->(r)

            WHERE e.claim_id = c.claim_id
              AND d.claim_id = c.claim_id
              AND r.claim_id = c.claim_id
              AND e.source_type = 'pdf'
              AND e.evidence_id = $evidence_id
              AND (c)-[:HAS_DOCUMENT]->(d)

            WITH collect(DISTINCT r) AS targets,
                 count(DISTINCT d) AS sources

            WHERE size(targets) = 1
              AND sources = 1

            WITH head(targets) AS target
        """ + update_clause

        client.query(query, {
            "claim_id": claim_id,
            "evidence_id": evidence_id,
            "value": facts[fact_name]
        })
