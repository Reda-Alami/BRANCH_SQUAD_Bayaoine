import hashlib
import json
import re
import math

from pathlib import Path

from jsonschema import Draft202012Validator


class EvidenceBuilder:

    FIELD_MAPPING = {
        "total_amount": "amount_eur",
        "declared_amount": "declared_amount_eur",
        "deductible_eur": "deductible_eur"
    }

    FIELD_LABELS = {
        "document_type": "document type",
        "document_id": "document identifier",
        "claim_id": "claim identifier",
        "policy_id": "policy identifier",
        "issue_date": "issue date",
        "total_amount": "total repair amount in EUR",
        "declared_amount": "declared amount in EUR",
        "currency": "currency",
        "incident_date": "incident date",
        "incident_type": "incident type",
        "description": "incident description",
        "product": "insurance product",
        "effective_from": "policy start date",
        "effective_to": "policy end date",
        "deductible_eur": "deductible in EUR",
        "coverage": "listed insurance coverages"
    }

    def __init__(self, schema_path=None):

        root = Path(__file__).resolve().parents[1]

        schema_path = (
            Path(schema_path)
            if schema_path
            else root / "contracts/evidence-store.schema.json"
        )

        with open(schema_path) as f:
            self.schema = json.load(f)

        self.validator = Draft202012Validator(
            self.schema
        )

        self.evidence_validator = Draft202012Validator(
            self.schema["properties"]["evidences"]["items"]
        )

    def generate_evidence_id(
        self,
        claim_id,
        source_ref,
        document_hash,
        field
    ):

        payload = json.dumps([
            claim_id,
            source_ref,
            document_hash,
            field
        ])

        digest = hashlib.sha256(
            payload.encode("utf-8")
        ).hexdigest()[:20]

        field_name = re.sub(
            r"[^a-z0-9-]",
            "-",
            field.lower()
        )

        return f"ev-doc-{digest}-{field_name}"

    def calculate_confidence(
        self,
        extraction_method,
        ocr_confidence=None
    ):

        if extraction_method == "digital_pdf":
            confidence = 0.99

        elif extraction_method == "ocr":

            confidence = (
                float(ocr_confidence)
                if ocr_confidence is not None
                else 0.0
            )

        else:
            raise ValueError("Unsupported extraction method")

        if not math.isfinite(confidence):
            raise ValueError("Invalid confidence")

        return round(
            max(0.0, min(1.0, confidence)),
            4
        )

    def validate_evidence(self, evidence):

        self.evidence_validator.validate(evidence)

        return True

    def validate_store(self, evidence_store):

        self.validator.validate(evidence_store)

        ids = [
            evidence["evidence_id"]
            for evidence in evidence_store["evidences"]
        ]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate evidence IDs")

        return True

    def build(
        self,
        extraction_result,
        file_path,
        expected_claim_id,
        expected_policy_id,
        page_number=1,
        extraction_method="digital_pdf",
        ocr_confidence=None,
        source_ref=None
    ):

        path = Path(file_path)

        if not path.is_file():
            raise ValueError("Source document not found")

        if not expected_claim_id or not expected_policy_id:
            raise ValueError("Claim and policy context required")

        document_hash = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        source_ref = (
            source_ref
            or f"{path.name}#page={page_number}"
        )

        fields = extraction_result["fields"]

        raw_fields = extraction_result.get(
            "raw_fields", {}
        )

        evidences = []
        issues = []

        # Missing fields
        for field in extraction_result.get(
            "missing_fields", []
        ):

            issues.append(
                f"missing_field:{field}"
            )

        # Invalid fields
        invalid_fields = set()

        for item in extraction_result.get(
            "invalid_fields", []
        ):

            invalid_fields.add(item["field"])

            issues.append(
                f"invalid_field:{item['field']}:"
                f"{item['reason']}"
            )

        # Contradictions
        contradictions = extraction_result.get(
            "contradictions", []
        )

        for item in contradictions:

            issues.append(
                f"contradiction:{item['type']}"
            )

        # Verify document ownership
        extracted_claim_id = fields.get("claim_id")
        extracted_policy_id = fields.get("policy_id")

        ownership_verified = (
            extracted_claim_id == expected_claim_id
            and extracted_policy_id == expected_policy_id
        )

        if extracted_claim_id is None:

            issues.append(
                "claim_identity_unverified"
            )

        elif extracted_claim_id != expected_claim_id:

            issues.append(
                "claim_identity_mismatch"
            )

        if extracted_policy_id is None:

            issues.append(
                "policy_identity_unverified"
            )

        elif extracted_policy_id != expected_policy_id:

            issues.append(
                "policy_identity_mismatch"
            )

        # Preserve review status
        if extraction_result["status"] != "success":

            issues.append(
                "needs_human_review"
            )

        confidence = self.calculate_confidence(
            extraction_method,
            ocr_confidence
        )

        # Do not associate unverified documents
        # with a claim automatically.
        if ownership_verified:

            for field, value in fields.items():

                if value is None:
                    continue

                if field in invalid_fields:
                    continue

                mapped_field = self.FIELD_MAPPING.get(
                    field, field
                )

                label = self.FIELD_LABELS.get(
                    field, field
                )

                attributes = {
                    "document_type":
                        extraction_result["document_type"],

                    "field": field,

                    "value": value,

                    mapped_field: value,

                    "raw_value": raw_fields.get(field),

                    "document_sha256": document_hash,

                    "document_id": fields.get(
                        "document_id"
                    ),

                    "page_number": page_number,

                    "extraction_method":
                        extraction_method,

                    "validation_status": "valid",

                    "document_review_required":
                        bool(issues),

                    "confidence_kind":
                        "heuristic"
                }

                evidence = {

                    "evidence_id":
                        self.generate_evidence_id(
                            expected_claim_id,
                            source_ref,
                            document_hash,
                            field
                        ),

                    "source_type": "pdf",

                    "source_ref": source_ref,

                    "claim": (
                        f"The document states the "
                        f"{label} as {value}."
                    ),

                    "confidence": confidence,

                    "attributes": attributes
                }

                self.validate_evidence(evidence)

                evidences.append(evidence)

        identity_mismatch = any(
            issue in {
                "claim_identity_mismatch",
                "policy_identity_mismatch"
            }
            for issue in issues
        )

        if contradictions or identity_mismatch:

            consistency_status = "inconsistent"

        elif issues:

            consistency_status = "ambiguous"

        else:

            consistency_status = "consistent"

        return {

            "claim_id": expected_claim_id,

            "document_type":
                extraction_result["document_type"],

            "source_ref": source_ref,

            "document_sha256": document_hash,

            "ownership_verified":
                ownership_verified,

            "status": (
                "needs_human_review"
                if issues
                else "success"
            ),

            "evidences": evidences,

            "consistency": {
                "status": consistency_status,
                "issues": sorted(set(issues))
            }
        }