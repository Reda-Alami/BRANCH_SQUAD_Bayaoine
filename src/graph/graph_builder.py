import json
import hashlib
from pathlib import Path

from jsonschema import Draft202012Validator

from src.graph.neo4j_client import Neo4jClient

from src.graph.dynamic_claim import (
    prepare_dynamic_claim,
    create_dynamic_entities
)

from src.graph.document_integrity import (
    prepare_document_hashes,
    synchronize_document_hashes
)

from src.graph.business_facts import (
    prepare_business_facts,
    synchronize_business_facts
)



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

def prepare_damage_nodes(evidence_store: dict) -> list[dict]:
    """Prepare and validate damage detections from image evidence."""

    classes = load_damage_classes()
    damages = []

    for evidence in evidence_store["evidences"]:

        if evidence["source_type"] != "image":
            continue

        attributes = evidence.get("attributes", {})

        # Ignore legacy image evidence without YOLO categories
        if (
            "class_id" not in attributes
            and "damage_type" not in attributes
        ):
            continue

        class_id = attributes.get("class_id")
        damage_type = attributes.get("damage_type")

        # Validate the shared class mapping
        if type(class_id) is not int or class_id not in classes:
            raise ValueError(
                f"Invalid damage class ID: {class_id}"
            )

        if damage_type != classes[class_id]:
            raise ValueError(
                f"Damage class mismatch: {class_id} / {damage_type}"
            )

        mask_area_ratio = attributes.get("mask_area_ratio")

        if mask_area_ratio is not None:
            if (
                type(mask_area_ratio) not in (int, float)
                or not 0 <= mask_area_ratio <= 1
            ):
                raise ValueError("Invalid mask area ratio")

        bounding_box = attributes.get("bounding_box")

        if bounding_box is not None:
            if (
                not isinstance(bounding_box, list)
                or len(bounding_box) != 4
                or not all(
                    type(value) in (int, float)
                    for value in bounding_box
                )
            ):
                raise ValueError("Invalid bounding box")

        damages.append({
            "damage_id": "damage-" + evidence["evidence_id"],
            "evidence_id": evidence["evidence_id"],
            "class_id": class_id,
            "damage_type": damage_type,
            "bounding_box": bounding_box,
            "mask_area_ratio": mask_area_ratio,
            "is_mock": attributes.get("is_mock")
        })

    return damages

def link_damages(
    client,
    claim_id: str,
    damages: list[dict]
) -> None:
    """Create damage nodes and link them to image evidence."""

    client.query("""
        UNWIND $damages AS damage

        MATCH (c:Claim {claim_id: $claim_id})
              -[:SUPPORTED_BY]->(e:Evidence {
                  claim_id: $claim_id,
                  evidence_id: damage.evidence_id
              })

        WHERE e.source_type = 'image'

        MERGE (d:Damage {
            claim_id: $claim_id,
            damage_id: damage.damage_id
        })

        SET d.class_id = damage.class_id,
            d.damage_type = damage.damage_type,
            d.bounding_box = damage.bounding_box,
            d.mask_area_ratio = damage.mask_area_ratio,
            d.is_mock = damage.is_mock

        MERGE (e)-[:DETECTS]->(d)

    """, {
        "claim_id": claim_id,
        "damages": damages
    })

def prepare_document_nodes(evidence_store: dict) -> list[dict]:
    """Prepare source documents and their provenance metadata."""

    documents = []

    for evidence in evidence_store["evidences"]:

        if evidence["source_type"] != "pdf":
            continue

        attributes = evidence.get("attributes", {})

        # Process structured document facts only.
        # Preserve the existing legacy repair estimate workflow.
        if "fact_type" not in attributes:
            continue

        document_type = attributes.get("document_type")
        source_ref = evidence.get("source_ref")

        if not isinstance(document_type, str) or not document_type.strip():
            raise ValueError("Missing document type")

        if not isinstance(source_ref, str) or "#" not in source_ref:
            raise ValueError("Invalid document source reference")

        source_path, fragment = source_ref.split("#", 1)

        if not source_path or not fragment:
            raise ValueError("Incomplete document source reference")

        relative_path = Path(source_path)

        if relative_path.is_absolute():
            raise ValueError("Absolute document paths are not allowed")

        file_path = (PROJECT_ROOT / relative_path).resolve()

        # Prevent access to files outside the authorized data directory.
        data_root = (PROJECT_ROOT / "data").resolve()

        if not file_path.is_relative_to(data_root):
            raise ValueError("Document outside authorized data directory")

        if not file_path.is_file():
            raise FileNotFoundError(
                f"Document not found: {source_path}"
            )

        normalized_path = file_path.relative_to(
            PROJECT_ROOT
        ).as_posix()

        file_hash = hashlib.sha256(
            file_path.read_bytes()
        ).hexdigest()

        # Identify the source independently of its content.
        document_id = "doc-path-" + hashlib.sha256(
            normalized_path.encode("utf-8")
        ).hexdigest()

        documents.append({
            "document_id": document_id,
            "evidence_id": evidence["evidence_id"],
            "document_type": document_type,
            "source_path": normalized_path,
            "file_hash": file_hash,
            "file_format": file_path.suffix.lower().lstrip("."),
            "is_synthetic": attributes.get("is_synthetic") is True,
            "is_mock": attributes.get("is_mock") is True
        })

    return documents

def link_documents(
    client,
    claim_id: str,
    documents: list[dict]
) -> None:
    """Create document nodes and evidence provenance relationships."""

    client.query("""
        UNWIND $documents AS document

        MATCH (c:Claim {claim_id: $claim_id})
              -[:SUPPORTED_BY]->(e:Evidence {
                  claim_id: $claim_id,
                  evidence_id: document.evidence_id
              })

        WHERE e.source_type = 'pdf'

        MERGE (d:Document {
            claim_id: $claim_id,
            document_id: document.document_id
        })

        SET d.document_type = document.document_type,
            d.source_path = document.source_path,
            d.file_hash = document.file_hash,
            d.file_format = document.file_format,
            d.is_synthetic = document.is_synthetic,
            d.is_mock = document.is_mock

        MERGE (c)-[:HAS_DOCUMENT]->(d)

        MERGE (e)-[:SOURCE]->(d)

    """, {
        "claim_id": claim_id,
        "documents": documents
    })

class TransactionQueryAdapter:
    """Execute existing graph queries inside one transaction."""

    def __init__(self, transaction):
        self.transaction = transaction

    def query(self, cypher, parameters=None):
        result = self.transaction.run(
            cypher,
            parameters or {}
        )

        return [record.data() for record in result]

def synchronize_evidence_links(
    client,
    claim_id: str,
    evidence_ids: list[str]
) -> None:
    """Synchronize active evidence and derived relationships."""

    # Disconnect evidence absent from the current EvidenceStore.
    client.query("""
        MATCH (c:Claim {claim_id: $claim_id})
              -[rel:SUPPORTED_BY]->(e:Evidence)

        WHERE e.claim_id = c.claim_id
          AND NOT (e.evidence_id IN $evidence_ids)

        DELETE rel

    """, {
        "claim_id": claim_id,
        "evidence_ids": evidence_ids
    })

    # Reset derived relationships for current evidence.
    # They will be rebuilt from the current input.
    client.query("""
        MATCH (e:Evidence {claim_id: $claim_id})
              -[rel:DESCRIBES|SOURCE|DETECTS]->(target)

        WHERE e.evidence_id IN $evidence_ids
          AND target.claim_id = $claim_id

        DELETE rel

    """, {
        "claim_id": claim_id,
        "evidence_ids": evidence_ids
    })

def build_graph(
    evidence_store: dict,
    dynamic_claim=None
) -> None:
    """Build a claim and its evidence graph in Neo4j."""

    # Validate input before database operations
    validate_evidence_store(evidence_store)

    dynamic_data = prepare_dynamic_claim(
        evidence_store, dynamic_claim
    )

    business_facts = prepare_business_facts(evidence_store)

    damages = prepare_damage_nodes(evidence_store)
    documents = prepare_document_nodes(evidence_store)

    document_hashes = prepare_document_hashes(
        evidence_store
    )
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

    evidence_ids = [
        evidence["evidence_id"]
        for evidence in evidences
    ]

    def write_graph(transaction):
        """Build the complete graph atomically."""
        client = TransactionQueryAdapter(transaction)

        # Acquire the claim write lock before synchronizing evidence.
        client.query("""
            MERGE (c:Claim {claim_id: $claim_id})
            SET c.domain = $domain
        """, {
            "claim_id": claim_id,
            "domain": evidence_store["domain"]
        })

        create_dynamic_entities(client, dynamic_data)

        synchronize_evidence_links(client, claim_id, evidence_ids)

        client.query(query, {
            "claim_id": claim_id,
            "domain": evidence_store["domain"],
            "evidences": evidences
        })

        link_documents(client, claim_id, documents)
        link_evidences(client, claim_id)

        synchronize_document_hashes(
            client,
            claim_id,
            document_hashes
        )

        synchronize_business_facts(
            client,
            claim_id,
            business_facts
        )
        link_damages(client, claim_id, damages)

    with Neo4jClient() as client:
        client.execute_write(write_graph)
