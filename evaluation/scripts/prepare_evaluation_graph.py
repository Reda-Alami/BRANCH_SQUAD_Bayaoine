"""Prepare evaluation graph parameters without database access."""

import hashlib
import json
import re
import sys

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))

from src.graph.graph_builder import (
    validate_evidence_store,
    prepare_document_nodes,
    prepare_damage_nodes
)

from src.graph.business_facts import prepare_business_facts

from src.graph.document_integrity import prepare_document_hashes


MANIFEST = ROOT / "evaluation/datasets/manifest.json"

POLICIES = ROOT / "data/synthetic-dataset/policies.json"

STORES = ROOT / "results/evaluation/pipeline/evidence_stores"

OUTPUT = ROOT / "results/evaluation/graph_seed_plan.json"


def load_json(path):

    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path):

    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):

    if not condition:
        raise ValueError(message)


def main():

    if OUTPUT.exists():
        raise FileExistsError("Graph seed plan already exists.")

    manifest = load_json(MANIFEST)

    policies = {
        item["policy_id"]: item
        for item in load_json(POLICIES)
    }

    claims = []
    estimates = []
    used_policies = {}

    seen = set()

    structured_document_count = 0
    damage_count = 0
    no_estimate_count = 0

    require(
        len(manifest["claims"]) == 60,
        "Unexpected dataset size"
    )

    print("=" * 65)
    print("VERICLAIM OFFLINE GRAPH SEED PREPARATION")
    print("=" * 65)

    for entry in manifest["claims"]:

        claim_id = entry["claim_id"]

        require(
            re.fullmatch(r"CLM-EVAL-\d{4}", claim_id),
            "Invalid evaluation claim identifier"
        )

        require(
            claim_id not in seen,
            "Duplicate claim identifier"
        )

        seen.add(claim_id)

        require(
            entry["is_synthetic"] is True,
            "Non-synthetic claim rejected"
        )

        source = ROOT / entry["source_ref"]

        expected_source = (
            ROOT / "data/evaluation" / claim_id / "claim.json"
        )

        require(
            source == expected_source,
            "Unexpected claim source"
        )

        require(
            source.resolve() == expected_source,
            "Non-canonical claim source"
        )

        for filename, digest in entry["files"].items():

            require(
                Path(filename).name == filename,
                "Invalid manifest filename"
            )

            path = source.parent / filename

            require(
                path.resolve() == path,
                "Non-canonical source path"
            )

            require(
                path.is_file() and sha256(path) == digest,
                "Source integrity mismatch: " + str(path)
            )

        claim = load_json(source)

        saved = load_json(STORES / f"{claim_id}.json")

        store = saved["evidence_store"]

        require(
            claim["claim_id"] == store["claim_id"] == claim_id,
            "Claim identity mismatch"
        )

        validate_evidence_store(store)

        require(
            all(
                item.get("attributes", {}).get("is_synthetic")
                is True
                for item in store["evidences"]
            ),
            "Unexpected non-synthetic evidence"
        )

        facts = prepare_business_facts(store)

        documents = prepare_document_nodes(store)

        damages = prepare_damage_nodes(store)

        legacy_documents = prepare_document_hashes(store)

        structured_document_count += len({
            item["document_id"] for item in documents
        })

        damage_count += len(damages)

        policy = policies[claim["policy_id"]]

        used_policies[policy["policy_id"]] = policy

        require(
            facts["incident_date"] == claim["incident"]["date"],
            "Incident date mismatch"
        )

        require(
            facts["incident_type"] == claim["incident"]["type"],
            "Incident type mismatch"
        )

        require(
            facts["declared_amount"]
            == claim["estimated_amount_eur"],
            "Declared amount mismatch"
        )

        claims.append({
            "claim_id": claim_id,
            "policy_id": claim["policy_id"],
            "domain": claim["domain"],
            "reported_by": claim["reported_by"],
            "estimated_amount_eur": facts["declared_amount"],
            "incident": {
                "date": facts["incident_date"],
                "type": facts["incident_type"],
                "description": claim["incident"]["description"]
            },
            "is_synthetic": True,
            "source_ref": entry["source_ref"],
            "evidence_store_sha256": sha256(
                STORES / f"{claim_id}.json"
            )
        })

        estimate_available = (
            "estimate_date" in facts
            and "estimate_amount" in facts
        )

        if not estimate_available:

            no_estimate_count += 1

            print(claim_id, "| No usable estimate")

            continue

        require(
            len(legacy_documents) == 1,
            "Ambiguous estimate source"
        )

        document = legacy_documents[0]

        require(
            set(document["evidence_ids"]) == {
                "ev-pdf-estimate-date",
                "ev-pdf-estimate-amount"
            },
            "Incomplete estimate evidence"
        )

        source_path = document["source_path"]

        require(
            source_path ==
            f"data/evaluation/{claim_id}/estimate.pdf",
            "Estimate source outside claim"
        )

        require(
            document["file_hash"] ==
            entry["files"]["estimate.pdf"],
            "Estimate hash mismatch"
        )

        for evidence in store["evidences"]:

            if evidence["evidence_id"] not in {
                "ev-pdf-estimate-date",
                "ev-pdf-estimate-amount"
            }:
                continue

            attrs = evidence["attributes"]

            require(
                attrs.get("ownership_verified") is True,
                "Unverified document ownership"
            )

            require(
                attrs.get("validation_status") == "valid",
                "Invalid estimate evidence"
            )

            require(
                attrs.get("document_review_required") is False,
                "Estimate requires human review"
            )

            require(
                attrs.get("document_sha256")
                == document["file_hash"],
                "Evidence hash mismatch"
            )

        document_id = "doc-path-" + hashlib.sha256(
            source_path.encode("utf-8")
        ).hexdigest()

        estimates.append({
            "claim_id": claim_id,
            "document_id": document_id,
            "estimate_id": claim_id + "-EST-001",
            "source_path": source_path,
            "file_hash": document["file_hash"],
            "file_format": "pdf",
            "document_type": "repair_estimate",
            "date": facts["estimate_date"],
            "amount_eur": facts["estimate_amount"],
            "is_synthetic": True,
            "is_mock": False,
            "evidence_ids": document["evidence_ids"]
        })

        print(
            f"{claim_id} | "
            f"Incident: {facts['incident_date']} | "
            f"Estimate: {facts['estimate_date']} | "
            f"EUR: {facts['estimate_amount']:.2f}"
        )

    require(
        len(claims) == len(estimates) + no_estimate_count,
        "Inconsistent graph preparation counts"
    )

    summary = {
        "claims": len(claims),
        "incidents": len(claims),
        "policies": len(used_policies),
        "repair_estimates": len(estimates),
        "estimate_documents": len(estimates),
        "claims_without_usable_estimate": no_estimate_count,
        "structured_document_candidates": structured_document_count,
        "damage_nodes": damage_count,
        "manifest_sha256": sha256(MANIFEST),
        "policies_sha256": sha256(POLICIES),
        "ground_truth_accessed": False,
        "neo4j_accessed": False
    }

    payload = {
        "summary": summary,
        "policies": list(used_policies.values()),
        "claims": claims,
        "estimates": estimates
    }

    OUTPUT.write_text(
        json.dumps(payload, indent=2) + "\n",
        encoding="utf-8"
    )

    print("\nGRAPH SEED PREPARATION SUMMARY")

    print(json.dumps(summary, indent=2))

    print("\nSaved:", OUTPUT)

    print("\nOFFLINE GRAPH PREPARATION: COMPLETED")


if __name__ == "__main__":
    main()
