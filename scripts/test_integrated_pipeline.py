import json
import time
import traceback
from pathlib import Path

from src.integration.orchestrator import VeriClaimOrchestrator

ROOT = Path(__file__).resolve().parents[1]

claims = json.loads(
    (ROOT / "data/synthetic-dataset/claims.json").read_text()
)

output = ROOT / "results/integration"
output.mkdir(parents=True, exist_ok=True)

orchestrator = VeriClaimOrchestrator(demo_mode=True)

success = 0
failures = 0

for claim in claims:

    print("\n" + "=" * 65)
    print("CLAIM:", claim["claim_id"])
    print("=" * 65)

    start = time.perf_counter()

    try:
        result = orchestrator.process(claim)

        store = result["evidence_store"]
        fraud = result["fraud_assessment"]

        print("Evidence count:", len(store["evidences"]))
        print("Fraud score:", fraud["score"])
        print("Assessment coverage:", fraud["assessment_coverage"])
        print("Triggered rules:", fraud["triggered_rules"])
        print("Unknown rules:", fraud["unknown_rules"])
        print("Consistency:", store["consistency"]["status"])
        print("Issues:", store["consistency"]["issues"])

        for rule in fraud["rule_results"]:
            print(
                rule["rule_id"],
                rule["status"],
                rule["explanation"]
            )

        result["processing_time_seconds"] = round(
            time.perf_counter() - start, 4
        )

        path = output / f"{claim['claim_id']}.json"

        path.write_text(
            json.dumps(
                result,
                indent=2,
                ensure_ascii=False
            )
        )

        success += 1

        print("[OK] Pipeline completed")
        print("Saved:", path)

    except Exception:
        failures += 1
        traceback.print_exc()

print("\n" + "=" * 65)
print("INTEGRATION SUMMARY")
print("=" * 65)
print("Total claims:", len(claims))
print("Success:", success)
print("Failures:", failures)

raise SystemExit(1 if failures else 0)
