import re
import unicodedata

from datetime import date
from decimal import Decimal
from time import perf_counter


class InformationExtractor:

    FIELD_LABELS = {
        "document_id": "Document ID",
        "claim_id": "Claim ID",
        "policy_id": "Policy ID",
        "issue_date": "Issue Date",
        "total_amount": "Total Amount",
        "declared_amount": "Declared Amount",
        "currency": "Currency",
        "incident_date": "Incident Date",
        "incident_type": "Incident Type",
        "description": "Description",
        "product": "Product",
        "effective_from": "Effective From",
        "effective_to": "Effective To",
        "deductible_eur": "Deductible",
        "coverage": "Coverage"
    }

    COMMON_FIELDS = [
        "document_id",
        "claim_id",
        "policy_id"
    ]

    REQUIRED_FIELDS = {

        "repair_estimate": [
            "issue_date",
            "total_amount",
            "currency"
        ],

        "accident_statement": [
            "incident_date",
            "incident_type",
            "description"
        ],

        "accident_report": [
            "incident_date",
            "incident_type",
            "description"
        ],

        "insurance_policy": [
            "product",
            "effective_from",
            "effective_to",
            "deductible_eur",
            "coverage"
        ]
    }

    OPTIONAL_FIELDS = {
        "repair_estimate": ["declared_amount"]
    }

    DATE_FIELDS = {
        "issue_date",
        "incident_date",
        "effective_from",
        "effective_to"
    }

    AMOUNT_FIELDS = {
        "total_amount",
        "declared_amount",
        "deductible_eur"
    }

    ID_PREFIXES = {
        "document_id": "DOC-",
        "claim_id": "CLM-",
        "policy_id": "POL-"
    }
    VALID_INCIDENT_TYPES = {
        "collision",
        "mechanical_failure"
    }

    VALID_PRODUCTS = {
        "auto-premium",
        "auto-standard",
        "auto-basic"
    }

    VALID_COVERAGES = {
        "collision_damage",
        "theft",
        "glass",
        "third_party_liability"
    }

    def __init__(self):

        labels = [
            re.escape(label)
            for label in self.FIELD_LABELS.values()
        ]

        self.label_pattern = "|".join(
            sorted(labels, key=len, reverse=True)
        )

    def normalize_text(self, text):

        text = unicodedata.normalize(
            "NFKC", text or ""
        )

        text = text.replace("\u00a0", " ")

        text = re.sub(
            r"\s+",
            " ",
            text
        )

        return text.strip()

    def extract_raw_field(self, text, field):

        label = re.escape(
            self.FIELD_LABELS[field]
        )

        pattern = (
            rf"\b{label}\b"
            rf"\s*[:=]?\s*"
            rf"(.*?)"
            rf"(?=\b(?:{self.label_pattern})\b"
            rf"|VeriClaim\s*\|"
            rf"|$)"
        )

        match = re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        if not match:
            return None

        value = match.group(1).strip()

        return value or None

    def normalize_field(self, field, value):

        if value is None:
            return None

        value = value.strip()

        # Dates
        if field in self.DATE_FIELDS:

            if not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}",
                value
            ):
                raise ValueError("Invalid date format")

            return date.fromisoformat(value).isoformat()

        # Financial amounts
        if field in self.AMOUNT_FIELDS:

            match = re.fullmatch(
                r"(\d+(?:[.,]\d{1,2})?)\s*EUR",
                value,
                flags=re.IGNORECASE
            )

            if not match:
                raise ValueError(
                    "Invalid amount or currency"
                )

            amount = Decimal(
                match.group(1).replace(",", ".")
            )

            return float(amount)

        # Identifiers
        if field in self.ID_PREFIXES:

            value = value.upper()

            if not value.startswith(
                self.ID_PREFIXES[field]
            ):
                raise ValueError("Invalid ID prefix")

            if not re.fullmatch(
                r"[A-Z0-9_-]+",
                value
            ):
                raise ValueError("Invalid ID format")

            return value

        # Currency
        if field == "currency":

            value = value.upper()

            if value != "EUR":
                raise ValueError("Unsupported currency")

            return value

        # Coverage validation
        if field == "coverage":

            coverages = [
                item.strip().lower()
                for item in value.split(",")
                if item.strip()
            ]

            if not coverages:
                raise ValueError("Empty coverage list")

            unknown = (
                set(coverages)
                - self.VALID_COVERAGES
            )

            if unknown:
                raise ValueError(
                    f"Unknown coverage: {sorted(unknown)}"
                )

            return coverages

        # Incident type normalization
        if field == "incident_type":

            normalized = value.lower().strip()

            normalized = re.sub(
                r"[\s_-]+",
                "_",
                normalized
            )

            if normalized not in self.VALID_INCIDENT_TYPES:

                raise ValueError(
                    f"Unknown incident type: {value}"
                )

            return normalized

        # Insurance product validation
        if field == "product":

            normalized = value.lower().strip()

            normalized = re.sub(
                r"[\s_-]+",
                "-",
                normalized
            )

            if normalized not in self.VALID_PRODUCTS:

                raise ValueError(
                    f"Unknown insurance product: {value}"
                )

            return normalized

        return value


    def extract(self, text, document_type):

        start_time = perf_counter()

        normalized_text = self.normalize_text(text)

        result = {
            "document_type": document_type,
            "status": "success",
            "fields": {
                "document_type": document_type
            },
            "raw_fields": {},
            "missing_fields": [],
            "invalid_fields": [],
            "contradictions": [],
            "issues": []
        }

        if document_type not in self.REQUIRED_FIELDS:

            result["status"] = "needs_human_review"

            result["issues"].append({
                "code": "unknown_document_type",
                "message": "Unsupported document type"
            })

            result["processing_time_seconds"] = round(
                perf_counter() - start_time,
                6
            )

            return result

        required = (
            self.COMMON_FIELDS
            + self.REQUIRED_FIELDS[document_type]
        )

        optional = self.OPTIONAL_FIELDS.get(
            document_type, []
        )

        for field in required + optional:

            raw_value = self.extract_raw_field(
                normalized_text,
                field
            )

            result["raw_fields"][field] = raw_value

            if raw_value is None:

                result["fields"][field] = None

                if field in required:

                    result["missing_fields"].append(
                        field
                    )

                continue

            try:

                result["fields"][field] = (
                    self.normalize_field(
                        field,
                        raw_value
                    )
                )

            except ValueError as error:

                result["fields"][field] = None

                result["invalid_fields"].append({
                    "field": field,
                    "raw_value": raw_value,
                    "reason": str(error)
                })

        fields = result["fields"]

        # Check potential amount discrepancy
        total = fields.get("total_amount")

        declared = fields.get("declared_amount")

        if total is not None and declared is not None:

            if abs(total - declared) > 0.01:

                result["contradictions"].append({
                    "type": "amount_mismatch",
                    "fields": [
                        "total_amount",
                        "declared_amount"
                    ],
                    "total_amount": total,
                    "declared_amount": declared,
                    "difference": round(
                        abs(total - declared), 2
                    )
                })

        # Check insurance policy dates
        effective_from = fields.get("effective_from")

        effective_to = fields.get("effective_to")

        if effective_from and effective_to:

            if effective_from > effective_to:

                result["contradictions"].append({
                    "type": "invalid_policy_period",
                    "fields": [
                        "effective_from",
                        "effective_to"
                    ]
                })

        # Final extraction status
        if (
            result["missing_fields"]
            or result["invalid_fields"]
            or result["contradictions"]
        ):

            result["status"] = "needs_human_review"

        result["processing_time_seconds"] = round(
            perf_counter() - start_time,
            6
        )

        return result