"""Normalize VeriClaim claim forms into a common structure."""

from copy import deepcopy
from pathlib import PurePosixPath


class FormNormalizer:

    IMAGE_EXTENSIONS = {
        ".jpg", ".jpeg", ".png", ".webp", ".svg"
    }

    DOCUMENT_EXTENSIONS = {
        ".pdf", ".txt"
    }

    AUDIO_EXTENSIONS = {
        ".wav", ".mp3", ".m4a", ".ogg"
    }

    def normalize(self, claim_data):

        if not isinstance(claim_data, dict):
            raise ValueError("Claim data must be a JSON object.")

        data = deepcopy(claim_data)

        fields = {}
        provenance = {}
        issues = []

        def read_path(path):

            current = data

            for key in path:

                if not isinstance(current, dict):
                    return False, None

                if key not in current:
                    return False, None

                current = current[key]

            return True, current

        def extract(field, *paths):

            candidates = []

            for path in paths:

                exists, value = read_path(path)

                if exists:

                    pointer = "/" + "/".join(path)

                    candidates.append((pointer, value))

            if not candidates:

                fields[field] = None
                return

            first_pointer, first_value = candidates[0]

            provenance[field] = [
                pointer for pointer, _ in candidates
            ]

            if any(
                type(value) is not type(first_value)
                or value != first_value
                for _, value in candidates
            ):

                fields[field] = None

                issues.append({
                    "code": "conflicting_field_values",
                    "field": field,
                    "sources": provenance[field]
                })

                return

            fields[field] = first_value

        extract("claim_id", ("claim_id",))

        extract("domain", ("domain",))

        if "domain" not in provenance:
            fields["domain"] = "auto"

        extract(
            "policy_id",
            ("policy_id",),
            ("policy", "policy_id")
        )

        extract(
            "incident_date",
            ("incident", "date")
        )

        extract(
            "incident_type",
            ("incident", "type")
        )

        extract(
            "incident_description",
            ("incident", "description")
        )

        extract(
            "incident_location",
            ("incident", "location")
        )

        extract(
            "estimated_amount_eur",
            ("estimated_amount_eur",),
            ("incident", "estimated_amount_eur")
        )

        extract("declared_at", ("declared_at",))

        extract("reported_by", ("reported_by",))

        extract(
            "declared_coverage",
            ("policy", "coverage")
        )

        extract(
            "declared_deductible_eur",
            ("policy", "deductible_eur")
        )

        for key in ("incident", "policy"):

            if key in data and not isinstance(data[key], dict):

                issues.append({
                    "code": "invalid_object",
                    "field": key
                })

        attachments, attachment_issues = (
            self.normalize_attachments(
                data.get("attachments", [])
            )
        )

        fields["attachments"] = attachments

        issues.extend(attachment_issues)

        if "attachments" in data:
            provenance["attachments"] = ["/attachments"]

        return {
            "normalized_claim": fields,
            "provenance": provenance,
            "issues": issues,
            "domain_inferred": "domain" not in provenance
        }

    def infer_attachment_type(self, path):

        extension = PurePosixPath(path).suffix.lower()

        if extension in self.IMAGE_EXTENSIONS:
            return "image"

        if extension in self.DOCUMENT_EXTENSIONS:
            return "pdf"

        if extension in self.AUDIO_EXTENSIONS:
            return "audio"

        return "unknown"

    def normalize_attachments(self, attachments):

        normalized = []
        issues = []

        if not isinstance(attachments, list):

            return [], [{
                "code": "invalid_attachments",
                "field": "attachments"
            }]

        for index, attachment in enumerate(attachments):

            source = f"/attachments/{index}"

            if isinstance(attachment, str):

                path = attachment.strip()
                declared_type = None

            elif isinstance(attachment, dict):

                path = attachment.get("path")
                declared_type = attachment.get("type")

            else:

                issues.append({
                    "code": "invalid_attachment",
                    "source": source
                })

                continue

            if not isinstance(path, str) or not path.strip():

                issues.append({
                    "code": "invalid_attachment_path",
                    "source": source
                })

                continue

            path = path.strip()

            inferred_type = self.infer_attachment_type(path)

            if inferred_type == "unknown":

                issues.append({
                    "code": "unsupported_attachment_type",
                    "source": source
                })

                continue

            if (
                declared_type is not None
                and declared_type != inferred_type
            ):

                issues.append({
                    "code": "attachment_type_mismatch",
                    "source": source
                })

                continue

            normalized.append({
                "type": inferred_type,
                "path": path,
                "source_ref": source,
                "mock": (
                    PurePosixPath(path).suffix.lower()
                    == ".svg"
                )
            })

        return normalized, issues
