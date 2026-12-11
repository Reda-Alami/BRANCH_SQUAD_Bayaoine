import re
import unicodedata

from time import perf_counter


class DocumentClassifier:

    RULES = {

        "repair_estimate": [
            (r"\bvehicle repair estimate\b", 10),
            (r"\brepair estimate\b", 5),
            (r"\btotal amount\b", 3),
            (r"\bissue date\b", 2),
            (r"\bcurrency\b", 1),
            (r"\bdeclared amount\b", 1)
        ],

        "accident_statement": [
            (r"\baccident statement\b", 10),
            (r"\bincident date\b", 2),
            (r"\bincident type\b", 2),
            (r"\bdescription\b", 1)
        ],

        "accident_report": [
            (r"\baccident report\b", 10),
            (r"\bincident date\b", 2),
            (r"\bincident type\b", 2),
            (r"\bdescription\b", 1)
        ],

        "insurance_policy": [
            (r"\bmotor insurance policy\b", 10),
            (r"\binsurance policy\b", 5),
            (r"\beffective from\b", 3),
            (r"\beffective to\b", 3),
            (r"\bdeductible\b", 3),
            (r"\bcoverage\b", 2),
            (r"\bproduct\b", 1)
        ]
    }

    def __init__(
        self,
        min_score=5,
        min_margin=3
    ):

        self.min_score = min_score
        self.min_margin = min_margin

    def normalize_text(self, text):

        text = unicodedata.normalize(
            "NFKC", text
        )

        text = text.lower()

        text = re.sub(r"\s+", " ", text)

        return text.strip()

    def classify(self, text):

        start_time = perf_counter()

        normalized_text = self.normalize_text(
            text or ""
        )

        scores = {}
        matched_rules = {}

        for document_type, rules in self.RULES.items():

            score = 0

            matches = []

            for pattern, weight in rules:

                if re.search(pattern, normalized_text):

                    score += weight

                    matches.append({
                        "pattern": pattern,
                        "weight": weight
                    })

            scores[document_type] = score

            matched_rules[document_type] = matches

        ranked = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True
        )

        best_class, best_score = ranked[0]

        second_score = ranked[1][1]

        margin = best_score - second_score

        total_score = sum(scores.values())

        confidence = (
            best_score / total_score
            if total_score > 0
            else 0.0
        )

        if (
            best_score < self.min_score
            or margin < self.min_margin
        ):

            predicted_class = "unknown"

            status = "needs_human_review"

        else:

            predicted_class = best_class

            status = "success"

        return {
            "document_type": predicted_class,

            "candidate_type": best_class,

            "confidence": round(confidence, 4),

            "classification_score": best_score,

            "score_margin": margin,

            "scores": scores,

            "matched_rules": matched_rules[best_class],

            "status": status,

            "processing_time_seconds": round(
                perf_counter() - start_time,
                6
            )
        }