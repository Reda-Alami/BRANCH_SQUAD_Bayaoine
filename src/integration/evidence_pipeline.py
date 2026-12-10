import json
import hashlib
from copy import deepcopy
from pathlib import Path

from agents.document_agent import DocumentAgent
from agents.evidence_builder import EvidenceBuilder

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/synthetic-dataset"


class FormAgent:

    def process(self, claim):
        incident = claim["incident"]
        source = (
            "data/synthetic-dataset/claims.json"
            f"#{claim['claim_id']}"
        )

        def evidence(eid, field, value, text, ref):
            return {
                "evidence_id": eid,
                "source_type": "form",
                "source_ref": source + ref,
                "claim": text,
                "confidence": 1.0,
                "attributes": {
                    field: value,
                    "is_synthetic": True,
                    "confidence_kind": "declared_value"
                }
            }

        return [
            evidence(
                "ev-form-incident-date",
                "incident_date",
                incident["date"],
                f"Declared incident date: {incident['date']}",
                "/incident/date"
            ),
            evidence(
                "ev-form-incident-type",
                "incident_type",
                incident["type"],
                f"Declared incident type: {incident['type']}",
                "/incident/type"
            ),
            evidence(
                "ev-form-declared-amount",
                "amount_eur",
                claim["estimated_amount_eur"],
                f"Declared amount: {claim['estimated_amount_eur']} EUR",
                "/estimated_amount_eur"
            )
        ]


class DocumentAdapter:

    def __init__(self):
        self.agent = DocumentAgent()

    def process(self, claim, path):
        path = Path(path).resolve()

        result = self.agent.process(
            file_path=str(path),
            expected_claim_id=claim["claim_id"],
            expected_policy_id=claim["policy_id"]
        )

        evidences = deepcopy(result["evidences"])

        for evidence in evidences:
            fragment = evidence["source_ref"].partition("#")[2]

            evidence["source_ref"] = (
                path.relative_to(ROOT).as_posix()
                + "#" + fragment
            )

            attrs = evidence["attributes"]

            attrs["ownership_verified"] = result.get(
                "ownership_verified", False
            )

            attrs["attachment_link_verified"] = result.get(
                "attachment_link_verified", False
            )

            attrs["is_synthetic"] = True

        aliases = []

        trusted_context = (
            result.get("ownership_verified", False)
            or result.get("attachment_link_verified", False)
        )

        if (
            trusted_context
            and result["status"] == "success"
            and result["document_type"] == "repair_estimate"
            and result["fields"].get("currency") == "EUR"
        ):
            mapping = {
                "issue_date": (
                    "ev-pdf-estimate-date",
                    "estimate_date"
                ),
                "total_amount": (
                    "ev-pdf-estimate-amount",
                    "amount_eur"
                )
            }

            for evidence in evidences:
                field = evidence["attributes"].get("field")

                if field not in mapping:
                    continue

                eid, key = mapping[field]

                alias = deepcopy(evidence)

                alias["evidence_id"] = eid

                alias["attributes"].update({
                    key: evidence["attributes"]["value"],
                    "original_evidence_id": evidence["evidence_id"],
                    "is_derived": True
                })

                aliases.append(alias)

        return evidences, aliases, result


class VisionAgent:

    def __init__(self):
        from ultralytics import YOLO

        self.model = YOLO(
            str(ROOT / "models/vision/yolo11s_seg_v1_best.pt")
        )

    def process(self, image_path):
        path = Path(image_path).resolve()

        relative_path = path.relative_to(ROOT).as_posix()

        digest = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()[:20]

        results = self.model.predict(
            source=str(path),
            device="cpu",
            conf=0.25,
            save=False,
            verbose=False
        )

        evidences = []

        for result in results:
            for index, box in enumerate(result.boxes):

                class_id = int(box.cls.item())
                damage_type = self.model.names[class_id]

                attrs = {
                    "class_id": class_id,
                    "damage_type": damage_type,
                    "bounding_box": box.xyxy[0].tolist(),
                    "model_version": "yolo11s-seg-v1",
                    "is_mock": False,
                    "same_vehicle_confirmed": False,
                    "same_incident_confirmed": False,
                    "comparison_scope_confirmed": False,
                    "image_coverage_adequate": False
                }

                if result.masks is not None:
                    mask = result.masks.data[index]

                    attrs["mask_area_ratio"] = float(
                        (mask > 0).float().mean().item()
                    )

                evidences.append({
                    "evidence_id": f"ev-image-{digest}-{index}",
                    "source_type": "image",
                    "source_ref": (
                        f"{relative_path}#detection-{index}"
                    ),
                    "claim": f"YOLO detected {damage_type}",
                    "confidence": float(box.conf.item()),
                    "attributes": attrs
                })

        return evidences


class EvidencePipeline:

    def __init__(self):
        self.form = FormAgent()
        self.document = DocumentAdapter()
        self.validator = EvidenceBuilder()
        self.vision = None

    def process(self, claim):
        evidences = self.form.process(claim)
        document_results = []
        issues = []
        aliases = []
        inconsistent = False

        for attachment in claim.get("attachments", []):
            path = (DATA / attachment).resolve()

            if not path.is_relative_to((ROOT / "data").resolve()):
                issues.append("invalid_attachment_path")
                continue

            if not path.is_file():
                issues.append(f"missing_attachment:{path.name}")
                continue

            suffix = path.suffix.lower()

            if suffix in {".pdf", ".txt"}:

                original, derived, result = (
                    self.document.process(claim, path)
                )

                evidences.extend(original)
                aliases.extend(derived)
                document_results.append(result)

                issues.extend(
                    result["consistency"]["issues"]
                )

                if result["consistency"]["status"] == "inconsistent":
                    inconsistent = True

            elif suffix in {".jpg", ".jpeg", ".png", ".webp"}:

                if self.vision is None:
                    self.vision = VisionAgent()

                evidences.extend(self.vision.process(path))

            elif suffix == ".svg":
                issues.append(
                    "synthetic_svg_not_analyzed_by_yolo"
                )

            else:
                issues.append(
                    f"unsupported_attachment:{path.name}"
                )

        # Legacy identifiers are unique per claim.
        # Multiple estimates must not be selected arbitrarily.
        for eid in {
            "ev-pdf-estimate-date",
            "ev-pdf-estimate-amount"
        }:
            candidates = [
                e for e in aliases
                if e["evidence_id"] == eid
            ]

            if len(candidates) == 1:
                evidences.append(candidates[0])

            elif len(candidates) > 1:
                issues.append(f"multiple_candidates:{eid}")

        ids = {e["evidence_id"] for e in evidences}

        if "ev-pdf-estimate-amount" not in ids:
            issues.append("missing_usable_repair_estimate")

        store = {
            "claim_id": claim["claim_id"],
            "domain": "auto",
            "evidences": evidences,
            "fraud": {
                "score": 0.0,
                "signals": []
            },
            "consistency": {
                "status": (
                    "inconsistent" if inconsistent
                    else "ambiguous" if issues
                    else "consistent"
                ),
                "issues": sorted(set(issues))
            }
        }

        self.validator.validate_store(store)

        return store, document_results
