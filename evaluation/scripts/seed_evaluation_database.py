"""Initialize the VeriClaim evaluation graph."""

import argparse
import hashlib
import json
import sys
import re

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))

PLAN = ROOT / "results/evaluation/graph_seed_plan.json"
MANIFEST = ROOT / "evaluation/datasets/manifest.json"
POLICIES = ROOT / "data/synthetic-dataset/policies.json"
STORES = ROOT / "results/evaluation/pipeline/evidence_stores"
CYPHER = ROOT / "evaluation/cypher"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_query(name):
    return (CYPHER / name).read_text(encoding="utf-8")


def validate_plan():

    plan = load_json(PLAN)
    manifest = load_json(MANIFEST)

    summary = plan["summary"]

    require(
        summary["manifest_sha256"] == sha256(MANIFEST),
        "Manifest integrity mismatch"
    )

    require(
        summary["policies_sha256"] == sha256(POLICIES),
        "Policy integrity mismatch"
    )

    require(len(plan["claims"]) == 60, "Invalid claim count")
    require(len(plan["policies"]) == 4, "Invalid policy count")
    require(len(plan["estimates"]) == 53, "Invalid estimate count")

    expected_ids = {
        item["claim_id"] for item in manifest["claims"]
    }

    actual_ids = {
        item["claim_id"] for item in plan["claims"]
    }

    require(
        len(actual_ids) == 60 and actual_ids == expected_ids,
        "Claim identity mismatch"
    )

    for entry in manifest["claims"]:

        claim_id = entry["claim_id"]

        require(
            re.fullmatch(r"CLM-EVAL-[0-9]{4}", claim_id),
            "Invalid claim identifier"
        )

        require(
            entry["is_synthetic"] is True,
            "Non-synthetic claim rejected"
        )

        folder = ROOT / "data/evaluation" / claim_id

        for filename, digest in entry["files"].items():

            require(
                Path(filename).name == filename,
                "Invalid source filename"
            )

            path = folder / filename

            require(
                path.resolve() == path
                and path.is_file()
                and sha256(path) == digest,
                "Source integrity mismatch: " + str(path)
            )

    for claim in plan["claims"]:

        path = STORES / f"{claim['claim_id']}.json"

        require(
            sha256(path) == claim["evidence_store_sha256"],
            "EvidenceStore integrity mismatch"
        )

        require(
            claim["is_synthetic"] is True,
            "Non-synthetic graph claim"
        )

    source_policies = {
        item["policy_id"]: item
        for item in load_json(POLICIES)
    }

    for policy in plan["policies"]:

        require(
            policy == source_policies.get(policy["policy_id"]),
            "Policy content mismatch"
        )

    estimate_ids = set()

    for estimate in plan["estimates"]:

        claim_id = estimate["claim_id"]

        require(
            claim_id in actual_ids,
            "Unknown estimate owner"
        )

        require(
            claim_id not in estimate_ids,
            "Duplicate repair estimate"
        )

        estimate_ids.add(claim_id)

        expected_path = (
            f"data/evaluation/{claim_id}/estimate.pdf"
        )

        require(
            estimate["source_path"] == expected_path,
            "Cross-claim estimate source"
        )

        require(
            sha256(ROOT / expected_path) == estimate["file_hash"],
            "Estimate hash mismatch"
        )

        require(
            estimate["is_synthetic"] is True
            and estimate["is_mock"] is False,
            "Invalid estimate provenance"
        )

    return plan


def seed_transaction(tx, plan):

    existing = tx.run(
        "MATCH (n) RETURN count(n) AS total"
    ).single().data()

    require(
        existing["total"] == 0,
        "Database is not empty. Refusing writes."
    )

    policies = tx.run(
        load_query("seed_policies.cypher"),
        policies=plan["policies"]
    ).single().data()

    claims = tx.run(
        load_query("seed_claims.cypher"),
        claims=plan["claims"]
    ).single().data()

    estimates = tx.run(
        load_query("seed_estimates.cypher"),
        estimates=plan["estimates"]
    ).single().data()

    require(
        policies["policies_processed"] == 4,
        "Policy count mismatch"
    )

    require(
        claims["claims_processed"] == 60
        and claims["incidents_processed"] == 60,
        "Claim count mismatch"
    )

    require(
        estimates["documents_processed"] == 53
        and estimates["estimates_processed"] == 53,
        "Estimate count mismatch"
    )

    verification = tx.run(
        load_query("verify_seed.cypher")
    ).single().data()

    expected = {
        "claims": 60,
        "incidents": 60,
        "policies": 4,
        "estimate_documents": 53,
        "repair_estimates": 53
    }

    require(
        verification == expected,
        "Graph cardinality mismatch"
    )

    violations = list(
        tx.run(load_query("verify_isolation.cypher"))
    )

    require(
        not violations,
        "Cross-claim relationships detected"
    )

    return verification


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--execute", action="store_true")

    parser.add_argument(
        "--confirm-isolated-instance",
        action="store_true"
    )

    args = parser.parse_args()

    plan = validate_plan()

    print("=" * 65)
    print("VERICLAIM EVALUATION DATABASE INITIALIZATION")
    print("=" * 65)

    print("Manifest integrity: PASSED")
    print("Policy integrity: PASSED")
    print("Source integrity: PASSED")
    print("EvidenceStore integrity: PASSED")

    print(json.dumps(plan["summary"], indent=2))

    if not args.execute:

        print("\nDRY RUN: PASSED")
        print("Neo4j accessed: NO")
        print("Database modified: NO")

        return

    require(
        args.confirm_isolated_instance,
        "Explicit isolation confirmation required"
    )

    from src.graph.neo4j_client import Neo4jClient

    client = Neo4jClient()

    require(
        client.database == "vericlaim-integration",
        "Unexpected database name"
    )

    with client:

        info = client.query(
            "CALL db.info() YIELD name RETURN name"
        )

        require(
            info[0]["name"] == "vericlaim-integration",
            "Unexpected connected database"
        )

        verification = client.execute_write(
            seed_transaction,
            plan
        )

    print(json.dumps(verification, indent=2))

    print("\nDATABASE INITIALIZATION: PASSED")


if __name__ == "__main__":
    main()
