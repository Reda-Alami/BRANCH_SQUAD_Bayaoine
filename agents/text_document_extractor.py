import re
import hashlib

from pathlib import Path
from datetime import date
from time import perf_counter


class TextDocumentExtractor:

    MAX_FILE_SIZE = 1024 * 1024

    PATTERNS = {
        "document_id":
            r"^Reference\s*:\s*(.+)$",

        "vehicle":
            r"^Vehicule\s*:\s*(.+)$",

        "damage_zone":
            r"^Zone\s*:\s*(.+)$",

        "total_amount":
            r"^Montant total TTC\s*:\s*(.+)$",

        "issue_date":
            r"^Date du devis\s*:\s*(.+)$"
    }

    def extract(self, file_path):

        start_time = perf_counter()

        path = Path(file_path)

        result = {
            "filename": path.name,
            "document_type": "repair_estimate",
            "status": "success",
            "fields": {},
            "raw_fields": {},
            "missing_fields": [],
            "invalid_fields": [],
            "errors": []
        }

        try:

            if not path.is_file():
                raise ValueError("File not found")

            if path.suffix.lower() != ".txt":
                raise ValueError("Unsupported format")

            if path.stat().st_size > self.MAX_FILE_SIZE:
                raise ValueError("File exceeds size limit")

            content = path.read_bytes()

            text = content.decode("utf-8-sig").strip()

            if not text:
                raise ValueError("Empty document")

            result["document_sha256"] = (
                hashlib.sha256(content).hexdigest()
            )

            if not re.search(
                r"\bDEVIS DE REPARATION\b",
                text,
                re.IGNORECASE
            ):
                raise ValueError("Unknown document type")

            for field, pattern in self.PATTERNS.items():

                matches = re.findall(
                    pattern,
                    text,
                    flags=re.MULTILINE | re.IGNORECASE
                )

                if not matches:

                    result["fields"][field] = None

                    result["missing_fields"].append(field)

                    continue

                if len(matches) != 1:

                    result["fields"][field] = None

                    result["invalid_fields"].append({
                        "field": field,
                        "reason": "Multiple field values"
                    })

                    continue

                value = matches[0].strip()

                result["raw_fields"][field] = value

                try:

                    if field == "total_amount":

                        amount_match = re.fullmatch(
                            r"(\d+(?:[.,]\d{1,2})?)\s*EUR",
                            value,
                            re.IGNORECASE
                        )

                        if not amount_match:
                            raise ValueError(
                                "Invalid amount or currency"
                            )

                        result["fields"][field] = float(
                            amount_match.group(1)
                            .replace(",", ".")
                        )

                        result["fields"]["currency"] = "EUR"

                    elif field == "issue_date":

                        result["fields"][field] = (
                            date.fromisoformat(value)
                            .isoformat()
                        )

                    else:

                        result["fields"][field] = value

                except ValueError as error:

                    result["fields"][field] = None

                    result["invalid_fields"].append({
                        "field": field,
                        "raw_value": value,
                        "reason": str(error)
                    })

            if (
                result["missing_fields"]
                or result["invalid_fields"]
            ):

                result["status"] = "needs_human_review"

        except Exception as error:

            result["status"] = "needs_human_review"

            result["errors"].append({
                "code": "invalid_input",
                "message": str(error)
            })

        finally:

            result["processing_time_seconds"] = round(
                perf_counter() - start_time,
                6
            )

        return result