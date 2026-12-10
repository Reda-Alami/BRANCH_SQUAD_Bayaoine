import json
from pathlib import Path

from jsonschema import Draft202012Validator

from src.graph.neo4j_client import Neo4jClient


# Project configuration
PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCHEMA_PATH = (
    PROJECT_ROOT / "contracts" / "evidence-store.schema.json"
)

CLASS_MAPPING_PATH = (
    PROJECT_ROOT / "models" / "vision" / "class_mapping.json"
)


def load_damage_classes() -> dict[int, str]:
    """Load and validate the shared YOLO damage class mapping."""

    mapping = json.loads(
        CLASS_MAPPING_PATH.read_text(encoding="utf-8")
    )

    classes = {
        int(class_id): label
        for class_id, label in mapping["id_to_class"].items()
    }

    if len(classes) != mapping["num_classes"]:
        raise ValueError("Invalid number of damage classes")

    if set(classes) != set(range(mapping["num_classes"])):
        raise ValueError("Invalid damage class IDs")

    if len(set(classes.values())) != len(classes):
        raise ValueError("Duplicate damage class labels")

    return classes


def validate_evidence_store(evidence_store: dict) -> None:
    """Validate the EvidenceStore structure and evidence identities."""

    schema = json.loads(
        SCHEMA_PATH.read_text(encoding="utf-8")
    )

    validator = Draft202012Validator(schema)
    validator.validate(evidence_store)

    # Ensure evidence IDs are unique within the claim
    evidence_ids = [
        evidence["evidence_id"]
        for evidence in evidence_store["evidences"]
    ]

    if len(evidence_ids) != len(set(evidence_ids)):
        raise ValueError("Duplicate evidence IDs detected")


def link_evidences(client, claim_id: str) -> None:
    """Link evidence nodes to their existing source entities."""

    # Link incident evidence to the reported incident
    client.query("""
        MATCH (c:Claim {claim_id: $claim_id})
              -[:SUPPORTED_BY]->(e:Evidence)

        MATCH (c)-[:REPORTS]->(i:Incident)

        WHERE e.claim_id = c.claim_id
          AND i.claim_id = c.claim_id
          AND e.source_type = 'form'
          AND e.evidence_id IN [
              'ev-form-incident-date',
              'ev-form-incident-type'
          ]

        MERGE (e)-[:DESCRIBES]->(i)
    """, {"claim_id": claim_id})

    # Link repair evidence to its exact source document
    client.query("""
        MATCH (c:Claim {claim_id: $claim_id})
              -[:SUPPORTED_BY]->(e:Evidence)

        MATCH (c)-[:HAS_DOCUMENT]->(d:Document)

        WHERE e.claim_id = c.claim_id
          AND d.claim_id = c.claim_id
          AND e.source_type = 'pdf'
          AND e.evidence_id IN [
              'ev-pdf-estimate-date',
              'ev-pdf-estimate-amount'
          ]
          AND split(e.source_ref, '#')[0] = d.source_path

        MERGE (e)-[:SOURCE]->(d)
    """, {"claim_id": claim_id})

    # Link repair evidence to the corresponding estimate
    client.query("""
        MATCH (c:Claim {claim_id: $claim_id})
              -[:SUPPORTED_BY]->(e:Evidence)

        MATCH (e)-[:SOURCE]->(d:Document)
                 -[:CONTAINS]->(r:RepairEstimate)

        WHERE e.claim_id = c.claim_id
          AND d.claim_id = c.claim_id
          AND r.claim_id = c.claim_id
          AND e.evidence_id IN [
              'ev-pdf-estimate-date',
              'ev-pdf-estimate-amount'
          ]

        WITH e, collect(DISTINCT r) AS estimates
        WHERE size(estimates) = 1

        WITH e, head(estimates) AS r
        MERGE (e)-[:DESCRIBES]->(r)
    """, {"claim_id": claim_id})


def build_graph(evidence_store: dict) -> None:
    """Build a claim and its evidence graph in Neo4j."""

    # Validate input before database operations
    validate_evidence_store(evidence_store)

    claim_id = evidence_store["claim_id"]

    evidences = []

    # Prepare Neo4j-compatible evidence properties
    for evidence in evidence_store["evidences"]:

        evidences.append({
            "evidence_id": evidence["evidence_id"],
            "source_type": evidence["source_type"],
            "source_ref": evidence.get("source_ref"),
            "claim": evidence["claim"],
            "confidence": evidence["confidence"],
            "attributes_json": json.dumps(
                evidence.get("attributes", {}),
                ensure_ascii=False
            )
        })

    # Create claim and evidence nodes
    query = """
    MERGE (c:Claim {claim_id: $claim_id})

    SET c.domain = $domain

    FOREACH (evidence IN $evidences |

        MERGE (e:Evidence {
            claim_id: $claim_id,
            evidence_id: evidence.evidence_id
        })

        SET e.source_type = evidence.source_type,
            e.source_ref = evidence.source_ref,
            e.claim = evidence.claim,
            e.confidence = evidence.confidence,
            e.attributes_json = evidence.attributes_json

        MERGE (c)-[:SUPPORTED_BY]->(e)
    )
    """

    # Execute graph construction
    with Neo4jClient() as client:

        client.query(query, {
            "claim_id": claim_id,
            "domain": evidence_store["domain"],
            "evidences": evidences
        })

        # Build evidence traceability relationships
        link_evidences(client, claim_id)