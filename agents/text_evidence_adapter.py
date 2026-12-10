import json

from pathlib import Path
from time import perf_counter

from agents.text_document_extractor import TextDocumentExtractor
from agents.evidence_builder import EvidenceBuilder


class TextEvidenceAdapter:

    FIELD_MAPPING = {
        "total_amount": "amount_eur"
    }

    SOURCE_LABELS = {
        "document_id": "Reference",
        "vehicle": "Vehicule",
        "damage_zone": "Zone",
        "total_amount": "Montant total TTC",
        "currency": "Montant total TTC",
        "issue_date": "Date du devis"
    }

    def __init__(self):

        self.root = Path(__file__).resolve().parents[1]

        self.extractor = TextDocumentExtractor()

        self.builder = EvidenceBuilder()

        self.claims_path = (
            self.root
            / "data/synthetic-dataset/claims.json"
        )

    def verify_attachment(
        self,
        file_path,
        claim_id,
        policy_id
    ):

        with open(self.claims_path) as f:
            claims = json.load(f)

        matching_claims = [
            claim for claim in claims
            if claim["claim_id"] == claim_id
            and claim["policy_id"] == policy_id
        ]

        if len(matching_claims) != 1:
            return False

        claim = matching_claims[0]

        attachments = {
            (
                self.claims_path.parent / attachment
            ).resolve()
            for attachment in claim.get("attachments", [])
        }

        return Path(file_path).resolve() in attachments

    def process(
        self,
        file_path,
        expected_claim_id,
        expected_policy_id
    ):

        start_time = perf_counter()

        path = Path(file_path)

        result = {
            "agent": "document_agent",
            "claim_id": expected_claim_id,
            "filename": path.name,
            "document_format": "text",
            "document_type": None,
            "extraction_method": "direct_text",
            "ocr_confidence": None,
            "status": "needs_human_review",
            "ownership_verified": False,
            "attachment_link_verified": False,
            "fields": {},
            "evidences": [],
            "consistency": {
                "status": "ambiguous",
                "issues": []
            },
            "errors": []
        }

        try:

            extraction = self.extractor.extract(path)

            result["fields"] = extraction["fields"]

            result["document_type"] = (
                extraction["document_type"]
            )

            result["errors"] = extraction["errors"]

            if extraction["status"] != "success":

                result["consistency"]["issues"].append(
                    "text_extraction_failed_or_incomplete"
                )

                return result

            attachment_verified = self.verify_attachment(
                path,
                expected_claim_id,
                expected_policy_id
            )

            result["attachment_link_verified"] = (
                attachment_verified
            )

            if not attachment_verified:

                result["consistency"]["issues"].append(
                    "attachment_link_unverified"
                )

                return result

            document_hash = extraction["document_sha256"]

            result["document_sha256"] = document_hash

            for field, value in extraction["fields"].items():

                if value is None:
                    continue

                mapped_field = self.FIELD_MAPPING.get(
                    field, field
                )

                label = self.SOURCE_LABELS.get(
                    field, field
                )

                relative_path = path.resolve().relative_to(
                    self.root
                ).as_posix()

                source_ref = f"{relative_path}#{label}"

                attributes = {
                    "document_type": "repair_estimate",
                    "document_format": "txt",
                    "field": field,
                    "value": value,
                    mapped_field: value,
                    "raw_value": extraction[
                        "raw_fields"
                    ].get(field),
                    "document_sha256": document_hash,
                    "extraction_method": "direct_text",
                    "attachment_link_verified": True,
                    "ownership_verified": False,
                    "validation_status": "valid",
                    "confidence_kind": "heuristic"
                }

                evidence = {
                    "evidence_id":
                        self.builder.generate_evidence_id(
                            expected_claim_id,
                            source_ref,
                            document_hash,
                            field
                        ),

                    "source_type": "pdf",

                    "source_ref": source_ref,

                    "claim": (
                        f"The attached repair estimate "
                        f"reports {field} as {value}."
                    ),

                    "confidence": 0.99,

                    "attributes": attributes
                }

                self.builder.validate_evidence(evidence)

                result["evidences"].append(evidence)

            # Extraction succeeded, but document ownership
            # is not independently verified.

            result["status"] = "success"

            result["consistency"] = {
                "status": "ambiguous",
                "issues": [
                    "document_identity_not_explicit"
                ]
            }

        except Exception as error:

            result["status"] = "needs_human_review"

            result["evidences"] = []

            result["errors"].append({
                "code": "extraction_failed",
                "message": str(error)
            })

            result["consistency"]["issues"].append(
                "text_document_processing_failed"
            )

        finally:

            result["processing_time_seconds"] = round(
                perf_counter() - start_time,
                6
            )

        return result