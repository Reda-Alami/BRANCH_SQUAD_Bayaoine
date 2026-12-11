import json
import time

from collections import Counter
from urllib.request import Request, urlopen
from src.graph.neo4j_client import Neo4jClient

BASE_URL = "http://127.0.0.1:8000"
CLAIM_ID = "CLM-SYN-003"
REPETITIONS = 3


def request(path, method="GET"):
    req = Request(BASE_URL + path, method=method)

    with urlopen(req, timeout=180) as response:
        return json.load(response)


def graph_snapshot():
    graph = request(
        f"/api/claims/{CLAIM_ID}/graph"
    )

    nodes = graph["nodes"]
    edges = graph["edges"]

    node_ids = [n["id"] for n in nodes]

    relationships = [
        (e["source"], e["label"], e["target"])
        for e in edges
    ]

    assert len(node_ids) == len(set(node_ids)), \
        "Duplicate node IDs"

    assert len(relationships) == len(set(relationships)), \
        "Duplicate relationships"

    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "node_types": dict(
            Counter(n["type"] for n in nodes)
        ),
        "edge_types": dict(
            Counter(e["label"] for e in edges)
        ),
        "node_ids": sorted(node_ids),
        "relationships": sorted(relationships)
    }


def database_checks():
    with Neo4jClient() as client:

        assert client.database == "vericlaim-integration"

        params = {"claim_id": CLAIM_ID}

        rows = client.query("""
            MATCH (c:Claim {claim_id: $claim_id})
            RETURN count(c) AS count
        """, params)

        assert rows[0]["count"] == 1, \
            "Invalid claim count"

        rows = client.query("""
            MATCH (d:Decision {claim_id: $claim_id})
            RETURN count(d) AS count
        """, params)

        assert rows[0]["count"] == 1, \
            "Invalid decision count"

        rows = client.query("""
            MATCH (e:Evidence {claim_id: $claim_id})
            WITH e.evidence_id AS evidence_id,
                 count(e) AS total
            WHERE total > 1
            RETURN evidence_id, total
        """, params)

        assert not rows, f"Duplicate evidence: {rows}"

        rows = client.query("""
            MATCH (s:FraudSignal {claim_id: $claim_id})
            WITH s.rule_id AS rule_id,
                 count(s) AS total
            WHERE total > 1
            RETURN rule_id, total
        """, params)

        assert not rows, f"Duplicate signals: {rows}"

        rows = client.query("""
            MATCH (c:Claim {claim_id: $claim_id})
                  -[:HAS_DECISION]->(d:Decision)
                  -[:JUSTIFIED_BY]->(e:Evidence)
            WHERE e.claim_id IS NULL
               OR e.claim_id <> c.claim_id
               OR NOT EXISTS {
                   MATCH (c)-[:SUPPORTED_BY]->(e)
               }
            RETURN e.evidence_id AS evidence_id
        """, params)

        assert not rows, f"Invalid citations: {rows}"


print("=" * 65)
print("VERICLAIM - GRAPH IDEMPOTENCE TEST")
print("=" * 65)

print("\nClaim:", CLAIM_ID)

baseline = None

for index in range(REPETITIONS):

    start = time.perf_counter()

    request(
        f"/api/claims/{CLAIM_ID}/analyze",
        method="POST"
    )

    current = graph_snapshot()

    database_checks()

    if baseline is None:
        baseline = current
    else:
        assert current == baseline, \
            "Graph changed after repeated analysis"

    elapsed = time.perf_counter() - start

    print(f"\n[PASS] Analysis {index + 1}")
    print("Nodes:", current["nodes"])
    print("Relationships:", current["edges"])
    print("Elapsed:", round(elapsed, 4), "seconds")

print("\nNODE TYPES")

for key, value in baseline["node_types"].items():
    print(key, ":", value)

print("\n" + "=" * 65)
print("[PASS] Graph idempotence")
print("[PASS] No duplicate claims")
print("[PASS] No duplicate decisions")
print("[PASS] No duplicate evidence")
print("[PASS] No duplicate fraud signals")
print("[PASS] Active citation integrity")
print("=" * 65)
