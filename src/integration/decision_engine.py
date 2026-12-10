import json
import re
from copy import deepcopy
from datetime import date
from pathlib import Path
from decimal import Decimal

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/synthetic-dataset"

CONTRACT = DATA / "contracts/auto-policy-synthetic.md"


class ContractReasoner:

    def __init__(self):
        self.policies = json.loads(
            (DATA / "policies.json").read_text()
        )

        content = CONTRACT.read_text()

        self.clauses = {}

        sections = re.split(
            r"(?m)^## Clause (C-\d+) - ",
            content
        )

        for index in range(1, len(sections), 2):
            self.clauses[sections[index]] = (
                sections[index + 1].strip()
            )

        assert set(self.clauses) == {
            "C-01", "C-02", "C-03",
            "C-04", "C-05"
        }

    def process(self, claim, store):

        evidence = {
            e["evidence_id"]: e
            for e in store["evidences"]
        }

        policies = [
            p for p in self.policies
            if p["policy_id"] == claim["policy_id"]
        ]

        result = {
            "coverage_candidate": "undetermined",
            "clause_ids": [],
            "evidence_ids": [],
            "eligible_amount_eur": None,
            "deductible_eur": None,
            "proposed_payment_eur": None,
            "reasons": []
        }

        # Register actual clauses as structured evidence.
        for clause_id, content in self.clauses.items():

            store["evidences"].append({
                "evidence_id": (
                    f"ev-contract-{clause_id.lower()}"
                ),
                "source_type": "contract",
                "source_ref": (
                    "data/synthetic-dataset/contracts/"
                    f"auto-policy-synthetic.md#{clause_id}"
                ),
                "claim": content,
                "confidence": 1.0,
                "attributes": {
                    "clause_id": clause_id
                }
            })

        if len(policies) != 1:
            result["reasons"].append(
                "Insurance policy unavailable or ambiguous."
            )
            return result

        policy = policies[0]

        required = [
            "ev-form-incident-date",
            "ev-form-incident-type"
        ]

        if not all(eid in evidence for eid in required):
            result["clause_ids"] = ["C-03"]
            result["reasons"].append(
                "Missing incident information."
            )
            return result

        incident_date = date.fromisoformat(
            evidence[required[0]]["attributes"]["incident_date"]
        )

        incident_type = (
            evidence[required[1]]["attributes"]["incident_type"]
        )

        active = (
            date.fromisoformat(policy["effective_from"])
            <= incident_date
            <= date.fromisoformat(policy["effective_to"])
        )

        result["evidence_ids"].extend(required)

        # Structured policy evidence.
        policy_evidence = {
            "evidence_id": "ev-contract-policy",
            "source_type": "contract",
            "source_ref": (
                "data/synthetic-dataset/policies.json"
                f"#{policy['policy_id']}"
            ),
            "claim": "Applicable insurance policy conditions.",
            "confidence": 1.0,
            "attributes": deepcopy(policy)
        }

        store["evidences"].append(policy_evidence)
        result["evidence_ids"].append(
            policy_evidence["evidence_id"]
        )

        if incident_type == "mechanical_failure":

            result["coverage_candidate"] = "not_covered"
            result["clause_ids"] = ["C-02"]

            result["reasons"].append(
                "Mechanical failure without insured collision "
                "is excluded from collision damage coverage."
            )

        elif incident_type == "collision":

            result["clause_ids"] = ["C-01"]

            if not active:

                result["coverage_candidate"] = "not_covered"
                result["reasons"].append(
                    "Incident outside policy effective dates."
                )

            elif "collision_damage" not in policy["coverage"]:

                result["coverage_candidate"] = "not_covered"
                result["reasons"].append(
                    "Collision damage coverage is absent."
                )

            elif (
                "ev-pdf-estimate-amount" not in evidence
                or "ev-form-incident-description" not in evidence
            ):

                result["clause_ids"].append("C-03")
                result["reasons"].append(
                    "Insufficient supporting evidence."
                )

            else:

                amount = Decimal(str(
                    evidence["ev-pdf-estimate-amount"]
                    ["attributes"]["amount_eur"]
                ))

                deductible = Decimal(str(
                    policy["deductible_eur"]
                ))

                if amount < 0 or deductible < 0:
                    raise ValueError("Invalid financial value")

                result.update({
                    "coverage_candidate": "covered",
                    "eligible_amount_eur": float(amount),
                    "deductible_eur": float(deductible),
                    "proposed_payment_eur": float(
                        max(Decimal("0"), amount - deductible)
                    )
                })

                result["clause_ids"].append("C-05")

                result["evidence_ids"].extend([
                    "ev-pdf-estimate-amount",
                    "ev-form-incident-description"
                ])

                result["reasons"].append(
                    "Collision coverage and policy dates match. "
                    "Final approval requires consistency validation."
                )

        else:

            result["clause_ids"] = ["C-03"]
            result["reasons"].append(
                "Unsupported incident type."
            )

        return result


class ConsistencyAuditor:

    def process(self, store, fraud):

        issues = list(store["consistency"]["issues"])

        triggered = [
            r for r in fraud["rule_results"]
            if r["status"] == "triggered"
        ]

        evidence_ids = sorted({
            eid
            for rule in triggered
            for eid in rule["evidence_ids"]
        })

        for rule in triggered:
            issues.append(
                f"{rule['rule_id']}: {rule['explanation']}"
            )

        if (
            triggered
            or store["consistency"]["status"] == "inconsistent"
        ):
            status = "inconsistent"

        elif issues:
            status = "ambiguous"

        else:
            status = store["consistency"]["status"]

        store["consistency"] = {
            "status": status,
            "issues": sorted(set(issues))
        }

        return {
            "status": status,
            "issues": sorted(set(issues)),
            "material_contradictions": bool(triggered),
            "triggered_rules": [
                r["rule_id"] for r in triggered
            ],
            "unknown_rules": fraud["unknown_rules"],
            "assessment_coverage": fraud["assessment_coverage"],
            "evidence_ids": evidence_ids
        }


class BlindArbiter:
    """
    Pure structured-data arbitration.

    No file access, Neo4j connection, model inference,
    raw document or raw image access.
    """

    def decide(self, store):

        reasoning = store["contract_reasoning"]
        audit = store["audit"]

        candidate = reasoning["coverage_candidate"]
        score = store["fraud"]["score"]

        clauses = list(reasoning["clause_ids"])
        evidence_ids = list(reasoning["evidence_ids"])
        reasons = list(reasoning["reasons"])

        payment = None

        if audit["material_contradictions"]:

            decision = (
                "not_covered"
                if candidate == "not_covered"
                else "undetermined"
            )

            route = "fraud_review"
            clauses.append("C-04")

            evidence_ids.extend(audit["evidence_ids"])

            reasons.append(
                "Material contradictions require fraud review. "
                "Fraud signals are not proof of fraud."
            )

        elif candidate == "not_covered":

            decision = "not_covered"

            route = (
                "automatic"
                if audit["status"] == "consistent"
                else "human_review"
            )

        elif (
            candidate == "covered"
            and audit["status"] == "consistent"
            and not audit["unknown_rules"]
        ):

            decision = "covered"
            route = "automatic"

            payment = reasoning["proposed_payment_eur"]

        else:

            decision = "undetermined"
            route = "human_review"
            clauses.append("C-03")

            reasons.append(
                "Unresolved uncertainty requires human review."
            )

        if score >= 0.5:
            fraud_risk = "high"

        elif audit["material_contradictions"]:
            fraud_risk = "elevated"

        elif audit["unknown_rules"]:
            fraud_risk = "unknown"

        else:
            fraud_risk = "low"

        clauses = sorted(set(clauses))

        evidence_ids.extend(
            f"ev-contract-{cid.lower()}"
            for cid in clauses
        )

        evidence_ids = sorted(set(evidence_ids))

        available = {
            e["evidence_id"]: e
            for e in store["evidences"]
        }

        if not set(evidence_ids).issubset(available):
            raise ValueError("citation_invalid")

        for cid in clauses:

            ev = available[
                f"ev-contract-{cid.lower()}"
            ]

            if (
                ev["source_type"] != "contract"
                or ev["attributes"].get("clause_id") != cid
            ):
                raise ValueError("citation_invalid")

        return {
            "claim_id": store["claim_id"],
            "coverage_decision": decision,
            "coverage_candidate": candidate,
            "route": route,
            "fraud_score": score,
            "fraud_risk": fraud_risk,
            "assessment_coverage": audit["assessment_coverage"],
            "clause_ids": clauses,
            "evidence_ids": evidence_ids,
            "citations": [
                {
                    "evidence_id": eid,
                    "source_ref": available[eid]["source_ref"]
                }
                for eid in evidence_ids
            ],
            "eligible_amount_eur": (
                reasoning["eligible_amount_eur"]
            ),
            "deductible_eur": reasoning["deductible_eur"],
            "proposed_payment_eur": (
                reasoning["proposed_payment_eur"]
            ),
            "approved_payment_eur": payment,
            "explanation": " ".join(reasons),
            "review_required": route != "automatic"
        }


class DecisionEngine:

    def __init__(self):

        self.reasoner = ContractReasoner()
        self.auditor = ConsistencyAuditor()
        self.arbiter = BlindArbiter()

        schema = json.loads(
            (ROOT / "contracts/evidence-store.schema.json")
            .read_text()
        )

        self.validator = Draft202012Validator(schema)

    def process(self, claim, result):

        store = deepcopy(result["evidence_store"])

        store["contract_reasoning"] = (
            self.reasoner.process(claim, store)
        )

        store["audit"] = self.auditor.process(
            store,
            result["fraud_assessment"]
        )

        self.validator.validate(store)

        ids = [
            e["evidence_id"]
            for e in store["evidences"]
        ]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate evidence identifiers")

        # Arbiter receives only the validated structured store.
        decision = self.arbiter.decide(deepcopy(store))

        result["evidence_store"] = store
        result["decision"] = decision

        return result
