"""Validate and enrich visual evidence for fraud rule R03."""

import hashlib
import math

from copy import deepcopy
from pathlib import Path

from src.graph.graph_builder import load_damage_classes


ROOT = Path(__file__).resolve().parents[2]


class VisionEvidenceAdapter:

    CONFIRMATION_FIELDS = (
        "same_vehicle_confirmed",
        "same_incident_confirmed",
        "comparison_scope_confirmed",
        "image_coverage_adequate"
    )

    def __init__(self, project_root=ROOT):

        self.root = Path(project_root).resolve()
        self.data_root = (self.root / "data").resolve()
        self.classes = load_damage_classes()

    @staticmethod
    def valid_bbox(bbox):

        if not isinstance(bbox, list) or len(bbox) != 4:
            return False

        if not all(
            type(value) in (int, float)
            and math.isfinite(value)
            for value in bbox
        ):
            return False

        x1, y1, x2, y2 = bbox

        return (
            x1 >= 0
            and y1 >= 0
            and x2 > x1
            and y2 > y1
        )

    def enrich(
        self,
        evidences,
        claim_id,
        trusted_context=None,
        is_synthetic=False
    ):

        if type(is_synthetic) is not bool:
            raise TypeError("is_synthetic must be boolean")

        if not isinstance(claim_id, str) or not claim_id.strip():
            raise ValueError("Invalid claim identifier")

        enriched = []
        issues = []
        hash_cache = {}

        for original in evidences:

            evidence = deepcopy(original)

            if evidence.get("source_type") != "image":
                enriched.append(evidence)
                continue

            eid = evidence.get("evidence_id", "unknown")

            attrs = evidence.get("attributes")

            if not isinstance(attrs, dict):
                issues.append(f"vision_invalid_attributes:{eid}")
                continue

            # Never trust confirmation flags supplied by detections.
            for field in self.CONFIRMATION_FIELDS:
                attrs[field] = False

            attrs.pop("context_verification_ref", None)
            attrs.pop("context_verification_method", None)

            # Do not relabel synthetic evidence as real.
            if not is_synthetic and (
                attrs.get("is_mock") is True
                or attrs.get("is_synthetic") is True
            ):
                issues.append(f"vision_synthetic_disabled:{eid}")
                continue

            attrs["is_synthetic"] = is_synthetic

            class_id = attrs.get("class_id")
            damage_type = attrs.get("damage_type")

            if (
                type(class_id) is not int
                or class_id not in self.classes
                or self.classes[class_id] != damage_type
            ):
                issues.append(f"vision_invalid_class:{eid}")
                continue

            confidence = evidence.get("confidence")

            if (
                type(confidence) not in (int, float)
                or not math.isfinite(confidence)
                or not 0 <= confidence <= 1
            ):
                issues.append(f"vision_invalid_confidence:{eid}")
                continue

            if not self.valid_bbox(attrs.get("bounding_box")):
                issues.append(f"vision_invalid_bbox:{eid}")
                continue

            if "mask_area_ratio" in attrs:

                ratio = attrs["mask_area_ratio"]

                if (
                    type(ratio) not in (int, float)
                    or not math.isfinite(ratio)
                    or not 0 <= ratio <= 1
                ):
                    issues.append(f"vision_invalid_mask:{eid}")
                    continue

            source_ref = evidence.get("source_ref")

            if not isinstance(source_ref, str):
                issues.append(f"vision_invalid_source:{eid}")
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
                issues.append(f"vision_invalid_source:{eid}")
                continue

            path = (self.root / source_path).resolve()

            if (
                not path.is_relative_to(self.data_root)
                or not path.is_file()
                or source_path != path.relative_to(
                    self.root
                ).as_posix()
                or path.suffix.lower() not in {
                    ".jpg", ".jpeg", ".png", ".webp"
                }
            ):
                issues.append(f"vision_invalid_source_path:{eid}")
                continue

            try:

                if path.stat().st_size > 15 * 1024 * 1024:
                    issues.append(f"vision_source_too_large:{eid}")
                    continue

                if path not in hash_cache:

                    hash_cache[path] = hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()

            except OSError:
                issues.append(f"vision_source_unreadable:{eid}")
                continue

            digest = hash_cache[path]

            previous_hash = attrs.get("image_sha256")

            if previous_hash is not None and previous_hash != digest:
                issues.append(f"vision_source_hash_mismatch:{eid}")
                continue

            attrs["image_sha256"] = digest

            context = None

            if isinstance(trusted_context, dict):
                context = trusted_context.get(source_path)

            verified = False

            if isinstance(context, dict):

                method = context.get("verification_method")
                reference = context.get("verification_ref")

                allowed_method = (
                    method == "human_verified"
                    or (
                        is_synthetic
                        and method == "synthetic_fixture"
                    )
                )

                verified = (
                    allowed_method
                    and context.get("claim_id") == claim_id
                    and context.get("image_sha256") == digest
                    and isinstance(reference, str)
                    and bool(reference.strip())
                    and all(
                        type(context.get(field)) is bool
                        for field in self.CONFIRMATION_FIELDS
                    )
                )

            if verified:

                for field in self.CONFIRMATION_FIELDS:
                    attrs[field] = context[field]

                attrs["context_verification_ref"] = (
                    context["verification_ref"]
                )

                attrs["context_verification_method"] = (
                    context["verification_method"]
                )

            if not all(
                attrs[field] is True
                for field in self.CONFIRMATION_FIELDS
            ):
                issues.append(f"vision_context_unconfirmed:{eid}")

            enriched.append(evidence)

        return enriched, sorted(set(issues))
