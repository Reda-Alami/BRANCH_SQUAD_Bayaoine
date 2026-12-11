"""Build explicit damage declarations for fraud rule R03."""

from src.graph.graph_builder import load_damage_classes


class StructuredDamageAdapter:

    def __init__(self):

        self.classes = load_damage_classes()
        self.valid_types = set(self.classes.values())

    def process(
        self,
        claim,
        source_ref,
        is_synthetic=False
    ):

        if type(is_synthetic) is not bool:
            raise TypeError("is_synthetic must be boolean")

        if not isinstance(claim, dict):
            return [], ["r03_invalid_claim"]

        issues = []

        has_types = "declared_damage_types" in claim
        has_exhaustive = "declaration_exhaustive" in claim

        # Never infer damage classes from free text.
        if not has_types and not has_exhaustive:
            return [], []

        if not has_types:
            return [], ["r03_missing_damage_types"]

        damage_types = claim["declared_damage_types"]

        if (
            not isinstance(damage_types, list)
            or not damage_types
        ):
            return [], ["r03_invalid_damage_types"]

        if not all(
            isinstance(item, str)
            and item in self.valid_types
            for item in damage_types
        ):
            return [], ["r03_unknown_damage_category"]

        if len(damage_types) != len(set(damage_types)):
            return [], ["r03_duplicate_damage_categories"]

        exhaustive = claim.get("declaration_exhaustive")

        if type(exhaustive) is not bool:
            return [], ["r03_invalid_exhaustive_flag"]

        if (
            not isinstance(source_ref, str)
            or not source_ref.strip()
        ):
            return [], ["r03_missing_source_reference"]

        source_path, separator, fragment = (
            source_ref.partition("#")
        )

        if not source_path.strip():
            return [], ["r03_invalid_source_reference"]

        pointer = fragment.rstrip("/") if separator else ""

        evidence_source = (
            source_path
            + "#"
            + pointer
            + "/declared_damage_types"
        )

        exhaustive_source = (
            source_path
            + "#"
            + pointer
            + "/declaration_exhaustive"
        )

        if not exhaustive:
            issues.append("r03_non_exhaustive_declaration")

        evidence = {
            "evidence_id": "ev-form-declared-damage",
            "source_type": "form",
            "source_ref": evidence_source,
            "claim": (
                "Declared damage categories: "
                + ", ".join(sorted(damage_types))
            ),
            "confidence": 1.0,
            "attributes": {
                "declared_damage_types": sorted(damage_types),
                "declaration_exhaustive": exhaustive,
                "declaration_exhaustive_source_ref":
                    exhaustive_source,
                "is_synthetic": is_synthetic,
                "is_mock": False,
                "verification_status": "self_reported",
                "confidence_kind":
                    "exact_structured_extraction"
            }
        }

        return [evidence], issues
