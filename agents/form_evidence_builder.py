"""Build schema-compatible evidence from validated claim forms."""

import json

from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class FormEvidenceBuilder:

    FIELD_MAPPING = {
        "incident_date": (
            "ev-form-incident-date",
            "incident_date",
            "Declared incident date"
        ),

        "incident_type": (
            "ev-form-incident-type",
            "incident_type",
            "Declared incident type"
        ),

        "estimated_amount_eur": (
            "ev-form-declared-amount",
            "amount_eur",
            "Declared repair amount in EUR"
        ),

        "policy_id": (
            "ev-form-policy-id",
            "policy_id",
            "Declared insurance policy identifier"
        ),

        "incident_description": (
            "ev-form-incident-description",
            "incident_description",
            "Declared incident description"
        ),

        "incident_location": (
            "ev-form-incident-location",
            "incident_location",
            "Declared incident location"
        ),

        "declared_at": (
            "ev-form-declared-at",
            "declared_at",
            "Claim declaration timestamp"
        ),

        "reported_by": (
            "ev-form-reported-by",
            "reported_by",
            "Declared reporting party"
        ),

        "declared_coverage": (
            "ev-form-declared-coverage",
            "declared_coverage",
            "Coverage stated in the claim form"
        ),

        "declared_deductible_eur": (
            "ev-form-declared-deductible",
            "declared_deductible_eur",
            "Deductible stated in the claim form in EUR"
        ),

        "domain": (
            "ev-form-domain",
            "domain",
            "Declared insurance domain"
        )
    }

    def __init__(self, schema_path=None):

        self.schema_path = (
            Path(schema_path)
            if schema_path is not None
            else PROJECT_ROOT
            / "contracts"
            / "evidence-store.schema.json"
        )

        self.schema = json.loads(
            self.schema_path.read_text(
                encoding="utf-8"
            )
        )

        Draft202012Validator.check_schema(self.schema)

        evidence_schema = (
            self.schema["properties"]
            ["evidences"]["items"]
        )

        self.evidence_validator = (
            Draft202012Validator(evidence_schema)
        )

    def build(
        self,
        validation_result,
        source_ref="claim.json",
        is_synthetic=False
    ):

        if not isinstance(source_ref, str):
            raise ValueError("Invalid source reference.")

        if not source_ref.strip():
            raise ValueError("Empty source reference.")

        if type(is_synthetic) is not bool:
            raise ValueError(
                "is_synthetic must be a boolean."
            )

        if not validation_result["identity_valid"]:

            return {
                "status": "needs_human_review",
                "evidences": [],
                "errors": ["invalid_claim_identity"]
            }

        fields = validation_result["valid_fields"]

        provenance = validation_result["provenance"]

        evidences = []

        for field, config in self.FIELD_MAPPING.items():

            if field not in fields:
                continue

            if (
                field == "domain"
                and validation_result.get(
                    "domain_inferred", False
                )
            ):
                continue

            # Only explicitly declared fields
            # can become form evidence.
            pointers = provenance.get(field, [])

            if not pointers:
                continue

            evidence_id, attribute, label = config

            value = fields[field]

            separator = (
                "" if "#" in source_ref else "#"
            )

            reference = (
                source_ref
                + separator
                + pointers[0]
            )

            evidence = {
                "evidence_id": evidence_id,

                "source_type": "form",

                "source_ref": reference,

                "claim": f"{label}: {value}",

                "confidence": 1.0,

                "attributes": {
                    attribute: value,

                    "field": field,

                    "value": value,

                    "validation_status": "valid",

                    "verification_status":
                        "self_reported",

                    "confidence_kind":
                        "extraction_certainty",

                    "is_synthetic": is_synthetic,

                    "source_pointers":
                        deepcopy(pointers),

                    "form_review_required": (
                        validation_result["status"]
                        != "success"
                    )
                }
            }

            self.evidence_validator.validate(
                evidence
            )

            evidences.append(evidence)

        evidence_ids = [
            item["evidence_id"]
            for item in evidences
        ]

        if len(evidence_ids) != len(set(evidence_ids)):

            raise ValueError(
                "Duplicate form evidence IDs."
            )

        return {
            "status": validation_result["status"],
            "evidences": evidences,
            "errors": []
        }
