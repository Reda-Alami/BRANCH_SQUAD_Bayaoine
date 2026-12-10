"""Validate normalized VeriClaim claim forms."""

import re

from datetime import date, datetime
from math import isfinite
from copy import deepcopy


class FormValidator:

    REQUIRED_FIELDS = {
        "claim_id",
        "domain",
        "policy_id",
        "incident_date",
        "incident_description",
        "estimated_amount_eur"
    }

    INCIDENT_TYPES = {
        "collision",
        "mechanical_failure",
        "theft",
        "glass_breakage",
        "fire",
        "vandalism",
        "natural_disaster",
        "other"
    }

    ATTACHMENT_TYPES = {
        "image",
        "pdf",
        "audio"
    }

    @staticmethod
    def valid_identifier(value, prefix):

        return (
            isinstance(value, str)
            and re.fullmatch(
                rf"{prefix}-[A-Z0-9]+(?:-[A-Z0-9]+)*",
                value
            ) is not None
        )

    @staticmethod
    def valid_text(value):

        return (
            isinstance(value, str)
            and bool(value.strip())
        )

    @staticmethod
    def valid_amount(value):

        if type(value) not in (int, float):
            return False

        try:

            return isfinite(value) and value >= 0

        except (OverflowError, TypeError):

            return False

    @staticmethod
    def valid_date(value):

        if not isinstance(value, str):
            return False

        try:

            parsed = date.fromisoformat(value)

            return parsed.isoformat() == value

        except ValueError:

            return False

    @staticmethod
    def valid_datetime(value):

        if not isinstance(value, str):
            return False

        if "T" not in value:
            return False

        try:

            parsed = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

            return (
                parsed.tzinfo is not None
                and parsed.utcoffset() is not None
            )

        except (ValueError, OverflowError):

            return False

    def validate(self, normalization_result):

        fields = deepcopy(
            normalization_result["normalized_claim"]
        )

        provenance = deepcopy(
            normalization_result["provenance"]
        )

        normalization_issues = deepcopy(
            normalization_result.get("issues", [])
        )

        valid_fields = {}

        missing_fields = []

        invalid_fields = {}

        warnings = []

        contradictions = []

        validators = {
            "claim_id": lambda v: self.valid_identifier(
                v, "CLM"
            ),

            "policy_id": lambda v: self.valid_identifier(
                v, "POL"
            ),

            "domain": lambda v: v == "auto",

            "incident_date": self.valid_date,

            "incident_type": lambda v: (
                isinstance(v, str)
                and v in self.INCIDENT_TYPES
            ),

            "incident_description": self.valid_text,

            "incident_location": self.valid_text,

            "estimated_amount_eur": self.valid_amount,

            "declared_at": self.valid_datetime,

            "reported_by": self.valid_text,

            "declared_coverage": self.valid_text,

            "declared_deductible_eur": self.valid_amount
        }

        conflicting_fields = {
            issue["field"]
            for issue in normalization_issues
            if issue.get("code")
            == "conflicting_field_values"
        }

        for field, validator in validators.items():

            value = fields.get(field)

            if field in conflicting_fields:

                invalid_fields[field] = (
                    "conflicting_field_values"
                )

                contradictions.append({
                    "code": "conflicting_field_values",
                    "field": field,
                    "sources": provenance.get(field, [])
                })

                continue

            if value is None:

                if field in provenance:

                    invalid_fields[field] = "null_value"

                elif field in self.REQUIRED_FIELDS:

                    missing_fields.append(field)

                elif field == "incident_type":

                    warnings.append({
                        "code": "missing_incident_type",
                        "field": field
                    })

                continue

            if validator(value):

                valid_fields[field] = value

            else:

                invalid_fields[field] = (
                    "invalid_field_value"
                )

        attachments = fields.get("attachments", [])

        valid_attachments = []

        seen_paths = set()

        for attachment in attachments:

            path = attachment.get("path")

            attachment_type = attachment.get("type")

            if (
                not isinstance(path, str)
                or not path.strip()
                or attachment_type not in self.ATTACHMENT_TYPES
                or "\x00" in path
            ):

                invalid_fields["attachments"] = (
                    "invalid_attachment"
                )

                continue

            if path in seen_paths:

                warnings.append({
                    "code": "duplicate_attachment",
                    "path": path
                })

                continue

            seen_paths.add(path)

            valid_attachments.append(attachment)

        valid_fields["attachments"] = valid_attachments

        if not valid_attachments:

            warnings.append({
                "code": "no_valid_attachments",
                "field": "attachments"
            })

        if (
            "incident_date" in valid_fields
            and "declared_at" in valid_fields
        ):

            incident_date = date.fromisoformat(
                valid_fields["incident_date"]
            )

            declaration_date = datetime.fromisoformat(
                valid_fields["declared_at"].replace(
                    "Z", "+00:00"
                )
            ).date()

            if incident_date > declaration_date:

                contradictions.append({
                    "code": "incident_after_declaration",
                    "incident_date": (
                        incident_date.isoformat()
                    ),
                    "declaration_date": (
                        declaration_date.isoformat()
                    )
                })

        identity_valid = all(
            field in valid_fields
            for field in (
                "claim_id",
                "policy_id",
                "domain"
            )
        )

        if contradictions:

            consistency_status = "inconsistent"

        elif (
            missing_fields
            or invalid_fields
            or normalization_issues
            or warnings
        ):

            consistency_status = "ambiguous"

        else:

            consistency_status = "consistent"

        issues = []

        issues.extend(
            f"missing_field:{field}"
            for field in missing_fields
        )

        issues.extend(
            f"invalid_field:{field}:{reason}"
            for field, reason in invalid_fields.items()
        )

        issues.extend(
            issue["code"]
            for issue in normalization_issues
        )

        issues.extend(
            issue["code"]
            for issue in contradictions
        )

        issues.extend(
            warning["code"]
            for warning in warnings
        )

        issues = list(dict.fromkeys(issues))

        return {
            "status": (
                "success"
                if consistency_status == "consistent"
                else "needs_human_review"
            ),

            "identity_valid": identity_valid,

            "valid_fields": valid_fields,

            "missing_fields": missing_fields,

            "invalid_fields": invalid_fields,

            "warnings": warnings,

            "contradictions": contradictions,

            "normalization_issues": normalization_issues,

            "provenance": provenance,

            "domain_inferred": normalization_result.get(
                "domain_inferred", False
            ),

            "consistency": {
                "status": consistency_status,
                "issues": issues
            }
        }
