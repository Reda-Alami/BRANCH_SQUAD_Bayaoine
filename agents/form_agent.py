"""VeriClaim Form Agent.

Normalize and validate claim declarations, then produce
structured evidence compatible with the EvidenceStore.
"""

from time import perf_counter
from copy import deepcopy

from agents.form_normalizer import FormNormalizer
from agents.form_validator import FormValidator
from agents.form_evidence_builder import FormEvidenceBuilder


class FormAgent:

    def __init__(self, schema_path=None):

        self.normalizer = FormNormalizer()

        self.validator = FormValidator()

        self.evidence_builder = FormEvidenceBuilder(
            schema_path=schema_path
        )

    def process(
        self,
        claim_data,
        source_ref="claim.json",
        is_synthetic=False
    ):

        start = perf_counter()

        result = {
            "agent": "form_agent",

            "claim_id": None,

            "domain": None,

            "status": "needs_human_review",

            "identity_valid": False,

            "normalized_claim": {},

            "provenance": {},

            "domain_inferred": False,

            "evidences": [],

            "validation": {
                "missing_fields": [],
                "invalid_fields": {},
                "warnings": [],
                "contradictions": [],
                "normalization_issues": []
            },

            "consistency": {
                "status": "ambiguous",
                "issues": []
            },

            "errors": [],

            "processing_time_seconds": 0.0
        }

        try:

            # Step 1: Validate input structure.

            if not isinstance(claim_data, dict):

                result["errors"].append(
                    "invalid_input:expected_json_object"
                )

                result["consistency"]["issues"].append(
                    "invalid_input"
                )

                return result

            # Step 2: Normalize the claim.

            normalization = self.normalizer.normalize(
                claim_data
            )

            normalized_claim = normalization[
                "normalized_claim"
            ]

            result["provenance"] = deepcopy(
                normalization["provenance"]
            )

            result["domain_inferred"] = normalization[
                "domain_inferred"
            ]

            # Step 3: Validate normalized fields.

            validation = self.validator.validate(
                normalization
            )

            valid_fields = validation["valid_fields"]

            result["identity_valid"] = validation[
                "identity_valid"
            ]

            result["claim_id"] = valid_fields.get(
                "claim_id"
            )

            result["domain"] = valid_fields.get(
                "domain"
            )

            result["status"] = validation["status"]

            result["consistency"] = deepcopy(
                validation["consistency"]
            )

            # Only expose validated values for downstream use.
            # Invalid and missing values remain in validation
            # diagnostics and the original input.

            result["normalized_claim"] = deepcopy(
                valid_fields
            )

            for key in result["validation"]:

                result["validation"][key] = deepcopy(
                    validation.get(key)
                )

            # Step 4: Reject invalid claim identities.

            if not validation["identity_valid"]:

                result["errors"].append(
                    "invalid_claim_identity"
                )

                result["status"] = "needs_human_review"

                return result

            # Step 5: Build structured form evidence.

            evidence_result = self.evidence_builder.build(
                validation_result=validation,
                source_ref=source_ref,
                is_synthetic=is_synthetic
            )

            result["evidences"] = evidence_result[
                "evidences"
            ]

            result["errors"].extend(
                evidence_result["errors"]
            )

            result["status"] = evidence_result[
                "status"
            ]

            if result["errors"]:

                result["status"] = "needs_human_review"

                if result["consistency"]["status"] == "consistent":

                    result["consistency"]["status"] = "ambiguous"

                result["consistency"]["issues"].append(
                    "evidence_generation_issue"
                )

        except Exception as exc:

            result["status"] = "needs_human_review"

            result["evidences"] = []

            result["errors"].append(
                f"form_processing_error:{type(exc).__name__}"
            )

            result["consistency"] = {
                "status": "ambiguous",
                "issues": [
                    "form_processing_failed"
                ]
            }

        finally:

            result["processing_time_seconds"] = (
                perf_counter() - start
            )

        return result
