import json
from pathlib import Path

from src.graph.graph_builder import (
    build_graph,
    validate_evidence_store
)
from src.graph.neo4j_client import Neo4jClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_PATH = (
    PROJECT_ROOT / "data/generated/evidence-stores"
)


def main():
    """Ingest and verify generated EvidenceStores."""

    files = sorted(INPUT_PATH.glob("CLM-SYN-*.json"))

    if not files:
        raise FileNotFoundError("No EvidenceStores found")

    stores = []

    # Validate all inputs before database writes
    for path in files:

        evidence_store = json.loads(
            path.read_text(encoding="utf-8")
        )

        validate_evidence_store(evidence_store)
        stores.append(evidence_store)

    print("EvidenceStores loaded:", len(stores))

    total_evidences = 0

    # Build each claim graph
    for evidence_store in stores:

        claim_id = evidence_store["claim_id"]
        expected_count = len(evidence_store["evidences"])

        build_graph(evidence_store)

        # Verify the generated graph
        with Neo4jClient() as client:

            result = client.query("""
                MATCH (c:Claim {claim_id: $claim_id})
                OPTIONAL MATCH
                    (c)-[r:SUPPORTED_BY]->(e:Evidence)

                RETURN count(DISTINCT c) AS claims,
                       count(DISTINCT e) AS evidences,
                       count(r) AS relationships
            """, {"claim_id": claim_id})

        assert result == [{
            "claims": 1,
            "evidences": expected_count,
            "relationships": expected_count
        }]

        total_evidences += expected_count

        print(
            f"{claim_id}: "
            f"{expected_count} evidences - SUCCESS"
        )

    print("Total evidences ingested:", total_evidences)
    print("EvidenceStore ingestion completed successfully")


if __name__ == "__main__":
    main()