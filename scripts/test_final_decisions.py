import json
import time
from pathlib import Path

from src.integration.orchestrator import VeriClaimOrchestrator

ROOT = Path.cwd()
DATA = ROOT / "data/synthetic-dataset"

claims = json.loads(
    (DATA / "claims.json").read_text()
)

expected = {
    e["claim_id"]: e
    for e in json.loads(
        (DATA / "expected-results.json").read_text()
    )
}

output = ROOT / "results/integration/final"
output.mkdir(parents=True, exist_ok=True)

orchestrator = VeriClaimOrchestrator(demo_mode=True)

metrics = {
    "coverage": 0,
    "routing": 0,
    "fraud_risk": 0,
    "required_clauses": 0
}

for claim in claims:

    start = time.perf_counter()

    result = orchestrator.process(claim)
    decision = result["decision"]

    target = expected[claim["claim_id"]]

    checks = {
        "coverage": (
            decision["coverage_decision"]
            == target["coverage_decision"]
        ),
        "routing": (
            decision["route"] == target["route"]
        ),
        "fraud_risk": (
            decision["fraud_risk"] == target["fraud_risk"]
        ),
        "required_clauses": set(
            target["required_citations"]
        ).issubset(decision["clause_ids"])
    }

    for key, passed in checks.items():
        metrics[key] += int(passed)

    result["evaluation"] = checks

    result["processing_time_seconds"] = round(
        time.perf_counter() - start, 4
    )

    print("\n" + "=" * 65)
    print("CLAIM:", claim["claim_id"])
    print("=" * 65)

    for key, value in decision.items():

        if key not in {"citations", "evidence_ids"}:
            print(f"{key}: {value}")

    print("\nEXPECTED VS ACTUAL")

    for key, passed in checks.items():
        print("[PASS]" if passed else "[DIFF]", key)

    print("Latency:", result["processing_time_seconds"])

    path = output / f"{claim['claim_id']}.json"

    path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False)
    )

print("\n" + "=" * 65)
print("FINAL EVALUATION")
print("=" * 65)

for key, value in metrics.items():
    print(f"{key}: {value}/{len(claims)}")

(output / "metrics.json").write_text(
    json.dumps(metrics, indent=2)
)
