import json
import hashlib
from copy import deepcopy
from pathlib import Path

from agents.document_agent import DocumentAgent
from agents.form_agent import FormAgent
from agents.evidence_builder import EvidenceBuilder

from src.integration.document_fact_adapter import DocumentFactAdapter
from src.integration.structured_damage_adapter import StructuredDamageAdapter
from src.integration.vision_evidence_adapter import VisionEvidenceAdapter

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/synthetic-dataset"


class DocumentAdapter:

    def __init__(self):
        self.agent = DocumentAgent()

    def process(self, claim, path, is_synthetic=False):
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

            attrs["is_synthetic"] = is_synthetic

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

        self.document_fact_adapter = DocumentFactAdapter()
        self.structured_damage_adapter = StructuredDamageAdapter()
        self.vision_evidence_adapter = VisionEvidenceAdapter()

    def process(
        self,
        claim,
        source_ref=None,
        is_synthetic=True,
        return_form_result=False
    ):
        if source_ref is None:
            manifest = DATA / "claims.json"
            payload = json.loads(manifest.read_text())

            if isinstance(payload, list):
                claims = payload
                prefix = "#"
            else:
                claims = payload["claims"]
                prefix = "#/claims"

            matches = [
                i for i, item in enumerate(claims)
                if item == claim
            ]

            if len(matches) != 1:
                raise ValueError(
                    "Explicit claim source_ref required"
                )

            source_ref = (
                "data/synthetic-dataset/claims.json"
                f"{prefix}/{matches[0]}"
            )

        form_result = self.form.process(
            claim_data=claim,
            source_ref=source_ref,
            is_synthetic=is_synthetic
        )

        if not form_result["identity_valid"]:
            raise ValueError("invalid_claim_identity")

        if form_result["errors"]:
            raise ValueError(
                f"form_processing_failed: {form_result['errors']}"
            )

        normalized = form_result["normalized_claim"]

        validated_claim = {
            "claim_id": normalized["claim_id"],
            "policy_id": normalized["policy_id"],
            "domain": normalized["domain"],
            "incident": {},
            "attachments": normalized.get("attachments", [])
        }

        for field, target in {
            "incident_date": "date",
            "incident_type": "type",
            "incident_description": "description",
            "incident_location": "location"
        }.items():
            if field in normalized:
                validated_claim["incident"][target] = normalized[field]

        if "estimated_amount_eur" in normalized:
            validated_claim["estimated_amount_eur"] = (
                normalized["estimated_amount_eur"]
            )

        evidences = deepcopy(form_result["evidences"])
        document_results = []
        issues = list(form_result["consistency"]["issues"])
        aliases = []

        declarations, declaration_issues = (
            self.structured_damage_adapter.process(
                claim=claim,
                source_ref=source_ref,
                is_synthetic=is_synthetic
            )
        )

        evidences.extend(declarations)
        issues.extend(declaration_issues)

        inconsistent = (
            form_result["consistency"]["status"]
            == "inconsistent"
        )

        if form_result["status"] != "success":
            issues.append("form_requires_human_review")

        source_path = source_ref.partition("#")[0]
        source_file = (ROOT / source_path).resolve()

        if not source_file.is_relative_to((ROOT / "data").resolve()):
            raise ValueError("invalid_claim_source")

        if not source_file.is_file():
            raise ValueError("missing_claim_source")

        # Verify that evidence references point to the
        # actual persisted claim, not modified in-memory data.
        try:

            persisted = json.loads(
                source_file.read_text(encoding="utf-8")
            )

            pointer = source_ref.partition("#")[2]

            if pointer:

                if not pointer.startswith("/"):
                    raise ValueError("Invalid JSON pointer")

                for token in pointer.split("/")[1:]:

                    token = token.replace(
                        "~1", "/"
                    ).replace("~0", "~")

                    if isinstance(persisted, list):

                        if not token.isdigit():
                            raise ValueError("Invalid list index")

                        persisted = persisted[int(token)]

                    elif isinstance(persisted, dict):

                        persisted = persisted[token]

                    else:

                        raise ValueError("Invalid JSON pointer")

        except (OSError, ValueError, KeyError, IndexError,
                TypeError) as error:

            raise ValueError(
                "invalid_claim_source_content"
            ) from error

        if persisted != claim:
            raise ValueError("claim_source_mismatch")

        attachment_base = source_file.parent
        seen_paths = set()
        seen_hashes = set()

        dynamic = claim.get("claim_origin") == "user_created"

        authorized_root = (
            attachment_base
            if dynamic
            else (ROOT / "data").resolve()
        )

        for attachment in normalized.get("attachments", []):
            path = (attachment_base / attachment["path"]).resolve()

            if path in seen_paths:
                issues.append("duplicate_resolved_attachment")
                continue

            seen_paths.add(path)

            if not path.is_relative_to(authorized_root):
                issues.append("invalid_attachment_path")
                continue

            if not path.is_file():
                issues.append(f"missing_attachment:{path.name}")
                continue

            if path.stat().st_size > 15 * 1024 * 1024:
                issues.append(f"attachment_too_large:{path.name}")
                continue

            digest = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()

            if digest in seen_hashes:
                issues.append("duplicate_attachment_content")
                continue

            seen_hashes.add(digest)

            suffix = path.suffix.lower()

            if dynamic and suffix not in {
                ".pdf", ".jpg", ".jpeg", ".png", ".webp"
            }:
                issues.append("unsupported_dynamic_attachment")
                continue

            if suffix in {".pdf", ".txt"}:

                original, derived, result = (
                    self.document.process(
                        validated_claim,
                        path,
                        is_synthetic=is_synthetic
                    )
                )

                try:

                    after_hash = hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()

                except OSError:

                    issues.append(
                        f"document_source_unreadable:{path.name}"
                    )
                    continue

                if after_hash != digest:

                    issues.append(
                        f"document_source_changed:{path.name}"
                    )
                    continue

                if any(
                    evidence.get("attributes", {}).get(
                        "document_sha256"
                    ) != digest
                    for evidence in original + derived
                ):

                    issues.append(
                        f"document_evidence_hash_mismatch:{path.name}"
                    )
                    continue

                for evidence in original + derived:
                    evidence.setdefault("attributes", {})[
                        "is_synthetic"
                    ] = is_synthetic

                original, fact_issues = (
                    self.document_fact_adapter.enrich(
                        evidences=original,
                        document_result=result,
                        claim=validated_claim,
                        is_synthetic=is_synthetic
                    )
                )

                issues.extend(fact_issues)

                evidences.extend(original)
                aliases.extend(derived)
                document_results.append(result)

                issues.extend(
                    result["consistency"]["issues"]
                )

                if result["consistency"]["status"] == "inconsistent":
                    inconsistent = True

            elif suffix in {".jpg", ".jpeg", ".png", ".webp"}:

                try:

                    if self.vision is None:
                        self.vision = VisionAgent()

                    before_hash = hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()

                    if before_hash != digest:
                        issues.append(
                            f"vision_source_changed:{path.name}"
                        )
                        continue

                    detections = self.vision.process(path)

                    after_hash = hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()

                    if before_hash != after_hash:
                        issues.append(
                            f"vision_source_changed:{path.name}"
                        )
                        continue

                    for evidence in detections:
                        attrs = evidence.setdefault(
                            "attributes", {}
                        )

                        attrs["image_sha256"] = before_hash

                    detections, vision_issues = (
                        self.vision_evidence_adapter.enrich(
                            evidences=detections,
                            claim_id=validated_claim["claim_id"],
                            trusted_context=None,
                            is_synthetic=is_synthetic
                        )
                    )

                    evidences.extend(detections)
                    issues.extend(vision_issues)

                    if not detections:
                        issues.append(
                            f"no_usable_visual_detection:{path.name}"
                        )

                except Exception as error:

                    issues.append(
                        f"vision_processing_failed:{path.name}:"
                        f"{type(error).__name__}"
                    )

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
            "claim_id": normalized["claim_id"],
            "domain": normalized["domain"],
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

        if return_form_result:
            return store, document_results, form_result, validated_claim

        return store, document_results
