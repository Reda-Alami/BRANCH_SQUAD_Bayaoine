"""Adapt validated document evidence for fraud rule R04."""

import hashlib
import math
import re

from copy import deepcopy
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class DocumentFactAdapter:

    SUPPORTED_FACT_TYPES = {
        "vehicle_reference",
        "incident_date"
    }

    def __init__(self, project_root=ROOT):

        self.root = Path(project_root).resolve()
        self.data_root = (self.root / "data").resolve()

    @staticmethod
    def valid_value(field, value):

        if not isinstance(value, str) or not value.strip():
            return False

        if field == "incident_date":

            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                return False

            try:
                date.fromisoformat(value)
                return True

            except ValueError:
                return False

        if field == "vehicle_reference":
            return True

        return False

    def enrich(
        self,
        evidences,
        document_result,
        claim,
        is_synthetic=False
    ):

        if type(is_synthetic) is not bool:
            raise TypeError("is_synthetic must be boolean")

        enriched = deepcopy(evidences)
        issues = []

        fields = document_result.get("fields", {})

        same_context = (
            document_result.get("ownership_verified") is True
            and isinstance(claim.get("claim_id"), str)
            and bool(claim["claim_id"].strip())
            and isinstance(claim.get("policy_id"), str)
            and bool(claim["policy_id"].strip())
            and fields.get("claim_id") == claim["claim_id"]
            and fields.get("policy_id") == claim["policy_id"]
        )

        hash_cache = {}

        for evidence in enriched:

            if evidence.get("source_type") != "pdf":
                continue

            attrs = evidence.get("attributes", {})
            field = attrs.get("field")

            if field not in self.SUPPORTED_FACT_TYPES:
                continue

            eid = evidence["evidence_id"]

            # Clear previous derived attributes before validation.
            for key in (
                "fact_type",
                "fact_value",
                "same_claim_context_confirmed"
            ):
                attrs.pop(key, None)

            attrs["is_synthetic"] = is_synthetic

            if not same_context:
                issues.append(f"r04_unverified_context:{eid}")
                continue

            if document_result.get("status") != "success":
                issues.append(f"r04_document_requires_review:{eid}")
                continue

            if (
                attrs.get("validation_status") != "valid"
                or attrs.get("document_review_required") is not False
            ):
                issues.append(f"r04_unvalidated_fact:{eid}")
                continue

            value = attrs.get("value")

            if (
                not self.valid_value(field, value)
                or fields.get(field) != value
            ):
                issues.append(f"r04_invalid_fact_value:{eid}")
                continue

            confidence = evidence.get("confidence")

            if (
                type(confidence) not in (int, float)
                or not math.isfinite(confidence)
                or not 0 <= confidence <= 1
            ):
                issues.append(f"r04_invalid_confidence:{eid}")
                continue

            document_type = attrs.get("document_type")

            if (
                not isinstance(document_type, str)
                or not document_type.strip()
                or document_type != document_result.get("document_type")
            ):
                issues.append(f"r04_invalid_document_type:{eid}")
                continue

            source_ref = evidence.get("source_ref", "")

            if not isinstance(source_ref, str):
                issues.append(f"r04_invalid_source:{eid}")
                continue

            source_path, separator, fragment = (
                source_ref.partition("#")
            )

            if (
                not separator
                or not source_path
                or not fragment
                or Path(source_path).is_absolute()
            ):
                issues.append(f"r04_invalid_source:{eid}")
                continue

            path = (self.root / source_path).resolve()

            if (
                not path.is_relative_to(self.data_root)
                or not path.is_file()
                or source_path != path.relative_to(
                    self.root
                ).as_posix()
            ):
                issues.append(f"r04_invalid_source_path:{eid}")
                continue

            if path.stat().st_size > 15 * 1024 * 1024:
                issues.append(f"r04_source_too_large:{eid}")
                continue

            try:

                if path not in hash_cache:

                    hash_cache[path] = hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()

            except OSError:
                issues.append(f"r04_source_unreadable:{eid}")
                continue

            if attrs.get("document_sha256") != hash_cache[path]:
                issues.append(f"r04_source_hash_mismatch:{eid}")
                continue

            attrs.update({
                "fact_type": field,
                "fact_value": value,
                "same_claim_context_confirmed": True
            })

        return enriched, sorted(set(issues))
