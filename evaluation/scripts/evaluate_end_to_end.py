"""Evaluate frozen VeriClaim predictions against approved annotations."""

import argparse
import hashlib
import json

from pathlib import Path
from collections import Counter
from statistics import mean
from decimal import Decimal

from metrics import (
    classification_metrics,
    rule_metrics,
    latency_metrics,
    safe_divide
)

ROOT = Path(__file__).resolve().parents[2]

MANIFEST = ROOT / "evaluation/datasets/manifest.json"

GROUND_TRUTH = (
    ROOT / "evaluation/ground_truth/expected_reviewed.json"
)

FREEZE = (
    ROOT / "evaluation/ground_truth/annotation_freeze.json"
)

RESULTS = ROOT / "results/evaluation/end_to_end"

OUTPUT = RESULTS / "metrics.json"

RULES = ["R01", "R02", "R03", "R04"]

COVERAGE_LABELS = [
    "covered",
    "not_covered",
    "undetermined"
]

ROUTE_LABELS = [
    "automatic",
    "human_review",
    "fraud_review"
]

RISK_LABELS = [
    "low",
    "elevated",
    "high",
    "unknown"
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def equal_payment(actual, expected):

    if actual is None or expected is None:
        return actual is None and expected is None

    return Decimal(str(actual)) == Decimal(str(expected))


def validate_annotations():

    truth = load_json(GROUND_TRUTH)
    freeze = load_json(FREEZE)

    require(
        truth["annotation_status"] == "approved",
        "Annotations have not been approved"
    )

    require(
        freeze["ground_truth_sha256"] == sha256(GROUND_TRUTH),
        "Frozen annotations integrity mismatch"
    )

    require(
        freeze["manifest_sha256"] == sha256(MANIFEST),
        "Frozen dataset integrity mismatch"
    )

    entries = truth["claims"]

    require(len(entries) == 60, "Invalid annotation count")

    annotations = {
        item["claim_id"]: item
        for item in entries
    }

    manifest = load_json(MANIFEST)

    expected_ids = {
        item["claim_id"]
        for item in manifest["claims"]
    }

    require(
        len(annotations) == 60
        and set(annotations) == expected_ids,
        "Annotation identity mismatch"
    )

    for item in entries:

        statuses = item["expected_rule_statuses"]

        require(
            set(statuses) == set(RULES),
            "Incomplete rule annotations"
        )

        require(
            set(statuses.values()).issubset({
                "triggered", "not_triggered", "unknown"
            }),
            "Invalid rule annotation"
        )

        require(
            set(item["expected_triggered_rules"]) == {
                rule for rule, status in statuses.items()
                if status == "triggered"
            },
            "Inconsistent triggered rule annotations"
        )

        require(
            set(item["expected_unknown_rules"]) == {
                rule for rule, status in statuses.items()
                if status == "unknown"
            },
            "Inconsistent unknown rule annotations"
        )

    return annotations, freeze


def load_predictions(annotations, freeze):

    summary = load_json(RESULTS / "summary.json")
    records = load_json(RESULTS / "records.json")
    failures = load_json(RESULTS / "failures.json")

    require(summary["complete"] is True, "Incomplete benchmark")

    require(not failures, "Benchmark contains failures")

    require(
        summary["successful_claims"] == 60,
        "Unexpected successful claim count"
    )

    require(
        summary["manifest_sha256"] == sha256(MANIFEST),
        "Prediction dataset mismatch"
    )

    require(
        summary["execution_mode"] == "synthetic_demo",
        "Unexpected execution mode"
    )

    require(
        summary["annotation_freeze_sha256"] == sha256(FREEZE),
        "Prediction annotation freeze mismatch"
    )

    require(len(records) == 60, "Invalid prediction count")

    predictions = {}

    for record in records:

        claim_id = record["claim_id"]

        require(
            claim_id in annotations,
            "Unexpected prediction claim"
        )

        require(
            claim_id not in predictions,
            "Duplicate prediction"
        )

        path = RESULTS / "predictions" / f"{claim_id}.json"

        require(
            path.resolve() == path,
            "Invalid prediction path"
        )

        require(
            record["prediction_file"]
            == path.relative_to(ROOT).as_posix(),
            "Prediction path mismatch"
        )

        require(
            sha256(path) == record["sha256"],
            "Prediction integrity mismatch"
        )

        prediction = load_json(path)

        result = prediction["result"]

        decision = result["decision"]
        assessment = result["fraud_assessment"]
        store = result["evidence_store"]

        require(
            all(
                obj["claim_id"] == claim_id
                for obj in [
                    prediction, result, decision,
                    assessment, store
                ]
            ),
            "Cross-claim prediction detected"
        )

        rule_results = assessment["rule_results"]

        require(
            len(rule_results) == 4
            and {r["rule_id"] for r in rule_results}
            == set(RULES),
            "Invalid fraud assessment rules"
        )

        require(
            all(r["claim_id"] == claim_id for r in rule_results),
            "Cross-claim rule result"
        )

        predictions[claim_id] = prediction

    require(
        set(predictions) == set(annotations),
        "Prediction and annotation identities differ"
    )

    return predictions, summary


def validate_citations(decision, store):

    evidence = {
        item["evidence_id"]: item
        for item in store["evidences"]
    }

    if len(evidence) != len(store["evidences"]):
        return False

    if not set(decision["evidence_ids"]).issubset(evidence):
        return False

    citations = decision["citations"]

    if len(citations) != len(decision["evidence_ids"]):
        return False

    if {
        citation["evidence_id"] for citation in citations
    } != set(decision["evidence_ids"]):
        return False

    for citation in citations:

        item = evidence.get(citation["evidence_id"])

        if item is None:
            return False

        if citation["source_ref"] != item["source_ref"]:
            return False

    for clause in decision["clause_ids"]:

        evidence_id = f"ev-contract-{clause.lower()}"

        item = evidence.get(evidence_id)

        if evidence_id not in decision["evidence_ids"]:
            return False

        if (
            item is None
            or item["source_type"] != "contract"
            or item["attributes"].get("clause_id") != clause
        ):
            return False

    return True


def evaluate(annotations, predictions, run_summary):

    expected_coverage = []
    predicted_coverage = []

    expected_routes = []
    predicted_routes = []

    expected_risks = []
    predicted_risks = []

    expected_rules = {rule: [] for rule in RULES}
    predicted_rules = {rule: [] for rule in RULES}

    latencies = []
    weighted_coverages = []

    records = []
    errors = []

    safety = Counter()
    explainability = Counter()

    groups = {}

    for claim_id, truth in sorted(annotations.items()):

        prediction = predictions[claim_id]
        result = prediction["result"]

        decision = result["decision"]
        assessment = result["fraud_assessment"]
        store = result["evidence_store"]

        statuses = {
            item["rule_id"]: item["status"]
            for item in assessment["rule_results"]
        }

        expected_coverage.append(
            truth["expected_coverage_decision"]
        )

        predicted_coverage.append(
            decision["coverage_decision"]
        )

        expected_routes.append(truth["expected_route"])
        predicted_routes.append(decision["route"])

        expected_risks.append(truth["expected_fraud_risk"])
        predicted_risks.append(decision["fraud_risk"])

        for rule in RULES:

            expected_rules[rule].append(
                truth["expected_rule_statuses"][rule]
            )

            predicted_rules[rule].append(statuses[rule])

        required = set(truth["required_citations"])
        actual = set(decision["clause_ids"])

        missing_clauses = sorted(required - actual)

        clauses_valid = not missing_clauses

        citations_valid = validate_citations(decision, store)

        explainability["required_clauses_present"] += int(
            clauses_valid
        )

        explainability["valid_citations"] += int(
            citations_valid
        )

        explainability["nonempty_explanations"] += int(
            bool(decision["explanation"].strip())
        )

        payment = decision["approved_payment_eur"]
        expected_payment = truth["expected_approved_payment_eur"]

        payment_valid = equal_payment(
            payment, expected_payment
        )

        safety["correct_payment_outcomes"] += int(
            payment_valid
        )

        if payment is not None:

            safety["approved_payments"] += 1

            if expected_payment is None:

                safety["unexpected_payment_authorizations"] += 1

            if (
                decision["route"] != "automatic"
                or decision["coverage_decision"] != "covered"
                or "triggered" in statuses.values()
                or "unknown" in statuses.values()
            ):
                safety["unsafe_payment_authorizations"] += 1

        expected_contradiction = (
            "triggered"
            in truth["expected_rule_statuses"].values()
        )

        if expected_contradiction:

            safety["expected_contradiction_cases"] += 1

            if decision["route"] != "fraud_review":

                safety["contradiction_cases_not_routed_to_fraud_review"] += 1

        checks = {
            "coverage": (
                decision["coverage_decision"]
                == truth["expected_coverage_decision"]
            ),
            "route": (
                decision["route"] == truth["expected_route"]
            ),
            "risk": (
                decision["fraud_risk"]
                == truth["expected_fraud_risk"]
            ),
            "rule_statuses": (
                statuses == truth["expected_rule_statuses"]
            ),
            "required_clauses": clauses_valid,
            "citation_integrity": citations_valid,
            "approved_payment": payment_valid
        }

        failed_checks = [
            name for name, passed in checks.items()
            if not passed
        ]

        record = {
            "claim_id": claim_id,
            "group": truth["group"],
            "checks": checks,
            "all_checks_passed": all(checks.values())
        }

        records.append(record)

        group = groups.setdefault(
            truth["group"],
            {"total": 0, "fully_correct": 0}
        )

        group["total"] += 1
        group["fully_correct"] += int(all(checks.values()))

        if failed_checks:

            errors.append({
                "claim_id": claim_id,
                "group": truth["group"],
                "failed_checks": failed_checks,
                "expected_coverage": truth["expected_coverage_decision"],
                "predicted_coverage": decision["coverage_decision"],
                "expected_route": truth["expected_route"],
                "predicted_route": decision["route"],
                "expected_risk": truth["expected_fraud_risk"],
                "predicted_risk": decision["fraud_risk"],
                "expected_rules": truth["expected_rule_statuses"],
                "predicted_rules": statuses,
                "missing_clauses": missing_clauses,
                "expected_payment_eur": expected_payment,
                "approved_payment_eur": payment
            })

        latencies.append(prediction["latency_ms"])

        weighted_coverages.append(
            assessment["assessment_coverage"]
        )

    total = len(records)

    for group in groups.values():

        group["exact_match_rate"] = safe_divide(
            group["fully_correct"], group["total"]
        )

    all_expected_rules = [
        status
        for rule in RULES
        for status in expected_rules[rule]
    ]

    all_predicted_rules = [
        status
        for rule in RULES
        for status in predicted_rules[rule]
    ]

    route_counts = Counter(predicted_routes)

    safety_keys = [
        "approved_payments",
        "correct_payment_outcomes",
        "unexpected_payment_authorizations",
        "unsafe_payment_authorizations",
        "expected_contradiction_cases",
        "contradiction_cases_not_routed_to_fraud_review"
    ]

    return {
        "total_claims": total,

        "coverage_metrics": classification_metrics(
            expected_coverage,
            predicted_coverage,
            COVERAGE_LABELS
        ),

        "routing_metrics": classification_metrics(
            expected_routes,
            predicted_routes,
            ROUTE_LABELS
        ),

        "risk_metrics": classification_metrics(
            expected_risks,
            predicted_risks,
            RISK_LABELS
        ),

        "individual_rule_metrics": {
            rule: rule_metrics(
                expected_rules[rule],
                predicted_rules[rule]
            )
            for rule in RULES
        },

        "pooled_rule_metrics": rule_metrics(
            all_expected_rules,
            all_predicted_rules
        ),

        "mean_weighted_assessment_coverage": mean(
            weighted_coverages
        ),

        "routing_distribution": dict(route_counts),

        "human_review_rate": safe_divide(
            route_counts["human_review"], total
        ),

        "fraud_review_rate": safe_divide(
            route_counts["fraud_review"], total
        ),

        "total_manual_review_rate": safe_divide(
            route_counts["human_review"]
            + route_counts["fraud_review"],
            total
        ),

        "financial_safety": {
            key: safety[key] for key in safety_keys
        },

        "explainability": {
            key: {
                "passed": explainability[key],
                "total": total,
                "rate": safe_divide(explainability[key], total)
            }
            for key in [
                "required_clauses_present",
                "valid_citations",
                "nonempty_explanations"
            ]
        },

        "exact_match_rate": safe_divide(
            sum(r["all_checks_passed"] for r in records),
            total
        ),

        "group_metrics": groups,

        "latency": latency_metrics(latencies),

        "throughput_claims_per_second": safe_divide(
            total, run_summary["total_runtime_seconds"]
        ),

        "records": records,
        "errors": errors
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--evaluate",
        action="store_true"
    )

    args = parser.parse_args()

    print("=" * 65)
    print("VERICLAIM END-TO-END EVALUATION")
    print("=" * 65)

    if not args.evaluate:

        print("DRY RUN: PASSED")
        print("Evaluation functions loaded successfully")
        print("Ground truth accessed: NO")
        print("Predictions accessed: NO")
        print("Neo4j accessed: NO")

        return

    require(
        not OUTPUT.exists(),
        "Evaluation results already exist"
    )

    annotations, freeze = validate_annotations()

    predictions, summary = load_predictions(
        annotations, freeze
    )

    metrics = evaluate(
        annotations,
        predictions,
        summary
    )

    metrics["experiment"] = "end_to_end_evaluation"

    metrics["evaluated_git_commit"] = summary["git_commit"]

    metrics["ground_truth_sha256"] = sha256(GROUND_TRUTH)

    metrics["annotation_freeze_sha256"] = sha256(FREEZE)

    metrics["prediction_index_sha256"] = sha256(
        RESULTS / "records.json"
    )

    metrics["ground_truth_accessed"] = True

    metrics["neo4j_accessed"] = False

    with OUTPUT.open("x", encoding="utf-8") as file:

        json.dump(
            metrics,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False
        )

        file.write("\n")

    print("Claims:", metrics["total_claims"])

    print(
        "Coverage accuracy:",
        metrics["coverage_metrics"]["accuracy"]
    )

    print(
        "Routing accuracy:",
        metrics["routing_metrics"]["accuracy"]
    )

    print(
        "Risk accuracy:",
        metrics["risk_metrics"]["accuracy"]
    )

    print(
        "Pooled rule accuracy:",
        metrics["pooled_rule_metrics"]["accuracy"]
    )

    print(
        "Exact match rate:",
        metrics["exact_match_rate"]
    )

    print(
        "Financial safety:",
        metrics["financial_safety"]
    )

    print("Claims with errors:", len(metrics["errors"]))

    print("\nSaved:", OUTPUT)

    print("\nEND-TO-END EVALUATION: COMPLETED")


if __name__ == "__main__":
    main()
