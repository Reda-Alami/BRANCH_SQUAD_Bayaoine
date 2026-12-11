import json
import logging
import tempfile
import threading
import time
import base64

from pathlib import Path
from collections import Counter
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool

from agents.document_agent import DocumentAgent
from agents.form_agent import FormAgent

from backend.claim_repository import (
    load_all_claims,
    load_policies,
    generate_claim_id,
    create_claim,
    is_dynamic_claim
)

from src.integration.orchestrator import VeriClaimOrchestrator

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/synthetic-dataset"
RESULTS = ROOT / "results/integration/final"
MODEL = ROOT / "models/vision/yolo11s_seg_v1_best.pt"

RESULTS.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger("vericlaim")

MAX_UPLOAD_SIZE = 15 * 1024 * 1024

analysis_lock = threading.RLock()
vision_lock = threading.Lock()

vision_model = None


def load_claims():
    return load_all_claims()


def get_claim(claim_id):
    for claim in load_claims():
        if claim["claim_id"] == claim_id:
            return claim

    raise HTTPException(
        status_code=404,
        detail="Claim not found"
    )


def load_result(claim_id):
    get_claim(claim_id)

    path = RESULTS / f"{claim_id}.json"

    if not path.is_file():
        return None

    return json.loads(path.read_text())


def save_result(claim_id, result):
    path = RESULTS / f"{claim_id}.json"
    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            result,
            indent=2,
            ensure_ascii=False
        )
    )

    temporary.replace(path)


@asynccontextmanager
async def lifespan(app):

    app.state.orchestrator = VeriClaimOrchestrator(
        demo_mode=True
    )

    app.state.dynamic_orchestrator = VeriClaimOrchestrator(
        demo_mode=False
    )

    print("[OK] Synthetic orchestrator initialized")
    print("[OK] Dynamic orchestrator initialized")

    yield


app = FastAPI(
    title="VeriClaim AI",
    description=(
        "Explainable multi-agent insurance "
        "claim analysis platform"
    ),
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"]
)


@app.get("/")
def root():
    return {
        "application": "VeriClaim AI",
        "version": "1.0.0",
        "documentation": "/docs",
        "mode": "synthetic_demo"
    }


@app.get("/api/health")
def health():

    graph_status = "unavailable"

    try:
        from src.graph.neo4j_client import Neo4jClient

        with Neo4jClient() as client:

            rows = client.query(
                "CALL db.info() YIELD name RETURN name"
            )

            if (
                rows
                and rows[0]["name"]
                == "vericlaim-integration"
            ):
                graph_status = "connected"

    except Exception:
        logger.exception("Neo4j health check failed")

    return {
        "status": (
            "healthy"
            if graph_status == "connected"
            and MODEL.is_file()
            else "degraded"
        ),
        "mode": "synthetic_demo",
        "services": {
            "api": "running",
            "neo4j": graph_status,
            "vision_model": (
                "available"
                if MODEL.is_file()
                else "missing"
            ),
            "document_agent": "configured",
            "form_agent": "configured",
            "decision_engine": "initialized"
        }
    }


@app.get("/api/claims")
def list_claims():

    items = []

    for claim in load_claims():

        result = load_result(claim["claim_id"])
        decision = result.get("decision", {}) if result else {}

        items.append({
            "claim_id": claim["claim_id"],
            "policy_id": claim["policy_id"],
            "incident": claim["incident"],
            "estimated_amount_eur": claim["estimated_amount_eur"],
            "status": "analyzed" if result else "pending",
            "decision": decision
        })

    return items


@app.get("/api/dashboard")
def dashboard():

    claims = list_claims()

    routes = Counter()
    decisions = Counter()

    evidence_count = 0
    fraud_alerts = 0
    analyzed = 0
    latencies = []
    coverages = []

    for claim in claims:

        result = load_result(claim["claim_id"])

        if not result:
            continue

        analyzed += 1

        decision = result["decision"]

        routes[decision["route"]] += 1

        decisions[
            decision["coverage_decision"]
        ] += 1

        evidence_count += len(
            result["evidence_store"]["evidences"]
        )

        if result["fraud_assessment"]["triggered_rules"]:
            fraud_alerts += 1

        coverages.append(
            decision["assessment_coverage"]
        )

        if "processing_time_seconds" in result:
            latencies.append(
                result["processing_time_seconds"]
            )

    return {
        "total_claims": len(claims),
        "analyzed_claims": analyzed,
        "pending_claims": len(claims) - analyzed,
        "fraud_alerts": fraud_alerts,
        "total_evidences": evidence_count,
        "routes": dict(routes),
        "decisions": dict(decisions),
        "average_latency_seconds": (
            round(sum(latencies) / len(latencies), 4)
            if latencies else None
        ),
        "average_assessment_coverage": (
            round(sum(coverages) / len(coverages), 4)
            if coverages else None
        ),
        "claims": claims
    }


@app.get("/api/claims/{claim_id}")
def claim_details(claim_id: str):

    claim = get_claim(claim_id)

    return {
        "claim": claim,
        "analysis": load_result(claim_id)
    }


def execute_claim(claim):

    with analysis_lock:

        claim = get_claim(claim["claim_id"])

        start = time.perf_counter()

        if is_dynamic_claim(claim["claim_id"]):

            source_ref = (
                f"data/claims/{claim['claim_id']}/claim.json"
            )

            result = app.state.dynamic_orchestrator.process(
                claim,
                source_ref=source_ref
            )

        else:
            result = app.state.orchestrator.process(claim)

        result["processing_time_seconds"] = round(
            time.perf_counter() - start, 4
        )

        save_result(claim["claim_id"], result)

        return result


@app.post("/api/claims/{claim_id}/analyze")
def analyze_claim(claim_id: str):

    claim = get_claim(claim_id)

    try:
        return execute_claim(claim)

    except HTTPException:
        raise

    except Exception:
        logger.exception("Claim analysis failed")

        raise HTTPException(
            status_code=500,
            detail="Claim analysis failed"
        )


@app.post("/api/analyze-all")
def analyze_all():

    results = []
    failures = []

    for claim in load_claims():

        try:
            result = execute_claim(claim)

            results.append({
                "claim_id": claim["claim_id"],
                "decision": result["decision"]
            })

        except Exception:
            logger.exception("Batch analysis failed")

            failures.append({
                "claim_id": claim["claim_id"],
                "error": "Analysis failed"
            })

    return {
        "success": len(results),
        "failures": len(failures),
        "results": results,
        "errors": failures
    }


@app.get("/api/claims/{claim_id}/graph")
def claim_graph(claim_id: str):

    get_claim(claim_id)

    from src.graph.neo4j_client import Neo4jClient

    query = """
    MATCH (c:Claim {claim_id: $claim_id})
    MATCH (c)-[r]->(n)
    WHERE type(r) IN [
        'SUPPORTED_BY',
        'REPORTS',
        'UNDER_POLICY',
        'HAS_DECISION'
    ]
    RETURN
        elementId(c) AS source_id,
        labels(c) AS source_labels,
        properties(c) AS source_properties,
        type(r) AS relationship,
        elementId(n) AS target_id,
        labels(n) AS target_labels,
        properties(n) AS target_properties

    UNION

    MATCH (c:Claim {claim_id: $claim_id})
          -[:SUPPORTED_BY]->(e:Evidence)
          -[r]->(n)
    WHERE n.claim_id = c.claim_id
      AND type(r) IN ['SOURCE', 'DESCRIBES', 'DETECTS']
    RETURN
        elementId(e) AS source_id,
        labels(e) AS source_labels,
        properties(e) AS source_properties,
        type(r) AS relationship,
        elementId(n) AS target_id,
        labels(n) AS target_labels,
        properties(n) AS target_properties

    UNION

    MATCH (c:Claim {claim_id: $claim_id})
          -[:HAS_DECISION]->(d:Decision)
          -[r]->(n)

    WHERE d.claim_id = c.claim_id
      AND (
          (
              type(r) = 'JUSTIFIED_BY'
              AND n:Evidence
              AND n.claim_id = c.claim_id
              AND EXISTS {
                  MATCH (c)-[:SUPPORTED_BY]->(n)
              }
          )
          OR (
              type(r) = 'APPLIES_CLAUSE'
              AND n:ContractClause
          )
          OR (
              type(r) = 'HAS_SIGNAL'
              AND n:FraudSignal
              AND n.claim_id = c.claim_id
          )
      )

    RETURN
        elementId(d) AS source_id,
        labels(d) AS source_labels,
        properties(d) AS source_properties,
        type(r) AS relationship,
        elementId(n) AS target_id,
        labels(n) AS target_labels,
        properties(n) AS target_properties

    UNION

    MATCH (c:Claim {claim_id: $claim_id})
          -[:HAS_DECISION]->(d:Decision)
          -[:HAS_SIGNAL]->(s:FraudSignal)
          -[r:BASED_ON]->(e:Evidence)

    WHERE d.claim_id = c.claim_id
      AND s.claim_id = c.claim_id
      AND e.claim_id = c.claim_id
      AND EXISTS {
          MATCH (c)-[:SUPPORTED_BY]->(e)
      }

    RETURN
        elementId(s) AS source_id,
        labels(s) AS source_labels,
        properties(s) AS source_properties,
        type(r) AS relationship,
        elementId(e) AS target_id,
        labels(e) AS target_labels,
        properties(e) AS target_properties
    """

    try:

        with Neo4jClient() as client:

            db = client.query(
                "CALL db.info() YIELD name RETURN name"
            )

            if db[0]["name"] != "vericlaim-integration":
                raise RuntimeError("Unexpected database")

            rows = client.query(
                query,
                {"claim_id": claim_id}
            )

    except Exception:
        logger.exception("Graph query failed")

        raise HTTPException(
            status_code=503,
            detail="Knowledge Graph unavailable"
        )

    nodes = {}
    edges = {}

    for row in rows:

        for side in ["source", "target"]:

            node_id = row[f"{side}_id"]
            labels = row[f"{side}_labels"]

            properties = json.loads(
                json.dumps(
                    row[f"{side}_properties"],
                    default=str
                )
            )

            name = next(
                (
                    properties[key]
                    for key in [
                        "coverage_decision",
                        "clause_id",
                        "rule_name",
                        "evidence_id",
                        "damage_type",
                        "document_id",
                        "incident_id",
                        "policy_id",
                        "claim_id"
                    ]
                    if key in properties
                ),
                labels[0]
            )

            nodes[node_id] = {
                "id": node_id,
                "label": str(name),
                "type": labels[0],
                "properties": properties
            }

        edge_id = (
            row["source_id"]
            + ":" + row["relationship"]
            + ":" + row["target_id"]
        )

        edges[edge_id] = {
            "id": edge_id,
            "source": row["source_id"],
            "target": row["target_id"],
            "label": row["relationship"]
        }

    return {
        "claim_id": claim_id,
        "nodes": list(nodes.values()),
        "edges": list(edges.values())
    }


async def read_upload(file, extensions):

    suffix = Path(file.filename or "").suffix.lower()

    if suffix not in extensions:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format"
        )

    content = await file.read(MAX_UPLOAD_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Empty file"
        )

    if len(content) > MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File exceeds 15 MB"
        )

    return content, suffix


def execute_vision(content, suffix):

    global vision_model

    import io
    import cv2
    from PIL import Image
    from ultralytics import YOLO

    try:
        with Image.open(io.BytesIO(content)) as image:

            if image.width * image.height > 25_000_000:
                raise ValueError("Image dimensions too large")

            image.verify()

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid or unsupported image"
        )

    with vision_lock:

        if vision_model is None:
            vision_model = YOLO(str(MODEL))

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / f"vehicle{suffix}"
            path.write_bytes(content)

            start = time.perf_counter()

            result = vision_model.predict(
                source=str(path),
                conf=0.25,
                device="cpu",
                save=False,
                verbose=False
            )[0]

            detections = []

            for index, box in enumerate(result.boxes):

                class_id = int(box.cls.item())

                detection = {
                    "detection_id": index,
                    "class_id": class_id,
                    "damage_type": result.names[class_id],
                    "confidence": float(box.conf.item()),
                    "bounding_box": box.xyxy[0].tolist()
                }

                if result.masks is not None:

                    detection["mask_area_ratio"] = float(
                        result.masks.data[index]
                        .float().mean().item()
                    )

                detections.append(detection)

            annotated = result.plot()

            success, encoded = cv2.imencode(
                ".jpg", annotated
            )

            if not success:
                raise RuntimeError("Image encoding failed")

            return {
                "model": "YOLO11s-seg",
                "mode": "real_inference",
                "detection_count": len(detections),
                "detections": detections,
                "processing_time_seconds": round(
                    time.perf_counter() - start, 4
                ),
                "annotated_image": (
                    "data:image/jpeg;base64,"
                    + base64.b64encode(
                        encoded.tobytes()
                    ).decode("ascii")
                ),
                "is_mock": False
            }


@app.post("/api/vision/analyze")
async def analyze_vision(file: UploadFile = File(...)):

    content, suffix = await read_upload(
        file, {".jpg", ".jpeg", ".png", ".webp"}
    )

    try:

        return await run_in_threadpool(
            execute_vision,
            content,
            suffix
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception("Vision inference failed")

        raise HTTPException(
            status_code=500,
            detail="Vision inference failed"
        )


def execute_document(content, suffix, claim_id, policy_id):

    with tempfile.TemporaryDirectory() as directory:

        path = Path(directory) / f"document{suffix}"
        path.write_bytes(content)

        agent = DocumentAgent()

        return agent.process(
            file_path=str(path),
            expected_claim_id=claim_id,
            expected_policy_id=policy_id
        )


@app.post("/api/documents/analyze")
async def analyze_document(
    file: UploadFile = File(...),
    claim_id: str = Form(...),
    policy_id: str = Form(...)
):

    content, suffix = await read_upload(
        file, {".pdf"}
    )

    try:

        return await run_in_threadpool(
            execute_document,
            content,
            suffix,
            claim_id,
            policy_id
        )

    except Exception:
        logger.exception("Document analysis failed")

        raise HTTPException(
            status_code=500,
            detail="Document analysis failed"
        )


# =========================================================
# FORM INTELLIGENCE
# =========================================================

@app.post("/api/forms/analyze")
async def analyze_form(
    file: UploadFile = File(...),
    is_synthetic: bool = Form(False)
):
    content, _ = await read_upload(file, {".json"})

    def reject_constant(value):
        raise ValueError("Invalid JSON constant")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    try:
        claim_data = json.loads(
            content.decode("utf-8-sig"),
            parse_constant=reject_constant,
            object_pairs_hook=unique_object
        )
    except (UnicodeError, ValueError, RecursionError):
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON document"
        )

    if not isinstance(claim_data, dict):
        raise HTTPException(
            status_code=400,
            detail="Expected a single claim JSON object"
        )

    source_ref = Path(
        file.filename or "claim.json"
    ).name

    try:
        agent = FormAgent()

        return await run_in_threadpool(
            agent.process,
            claim_data=claim_data,
            source_ref=source_ref,
            is_synthetic=is_synthetic
        )

    except Exception:
        logger.exception("Form analysis failed")

        raise HTTPException(
            status_code=500,
            detail="Form analysis failed"
        )


# =========================================================
# DYNAMIC CLAIM MANAGEMENT
# =========================================================

@app.get("/api/policies")
def list_policies():
    return load_policies()


@app.post("/api/claims", status_code=201)
async def register_claim(
    policy_id: str = Form(...),
    incident_type: str = Form(...),
    incident_date: str = Form(...),
    description: str = Form(...),
    estimated_amount_eur: float = Form(...),
    location: str = Form(""),
    images: list[UploadFile] = File(default=[]),
    documents: list[UploadFile] = File(default=[])
):
    import io
    import math

    from datetime import date
    from PIL import Image
    import fitz

    policies = {
        policy["policy_id"]: policy
        for policy in load_policies()
    }

    if policy_id not in policies:
        raise HTTPException(
            status_code=400,
            detail="Unknown insurance policy"
        )

    allowed_types = {
        "collision",
        "mechanical_failure",
        "theft",
        "glass_breakage",
        "fire",
        "vandalism",
        "natural_disaster",
        "other"
    }

    if incident_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Unsupported incident type"
        )

    try:
        parsed_date = date.fromisoformat(incident_date)

        if parsed_date.isoformat() != incident_date:
            raise ValueError()

        if parsed_date > date.today():
            raise ValueError()

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid incident date"
        )

    if (
        not math.isfinite(estimated_amount_eur)
        or estimated_amount_eur < 0
        or estimated_amount_eur > 100_000_000
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid estimated amount"
        )

    description = description.strip()
    location = location.strip()

    if not description or len(description) > 5000:
        raise HTTPException(
            status_code=400,
            detail="Description must contain 1 to 5000 characters"
        )

    if len(location) > 200:
        raise HTTPException(
            status_code=400,
            detail="Location is too long"
        )

    if len(images) > 10 or len(documents) > 5:
        raise HTTPException(
            status_code=400,
            detail="Maximum 10 images and 5 documents"
        )

    attachments = []
    total_size = 0
    max_total_size = 50 * 1024 * 1024

    for image in images:

        content, suffix = await read_upload(
            image,
            {".jpg", ".jpeg", ".png", ".webp"}
        )

        total_size += len(content)

        if total_size > max_total_size:
            raise HTTPException(
                status_code=413,
                detail="Total attachments exceed 50 MB"
            )

        try:
            with Image.open(io.BytesIO(content)) as img:

                expected = {
                    ".jpg": "JPEG",
                    ".jpeg": "JPEG",
                    ".png": "PNG",
                    ".webp": "WEBP"
                }

                if img.format != expected[suffix]:
                    raise ValueError("Image format mismatch")

                if img.width * img.height > 25_000_000:
                    raise ValueError("Image too large")

                img.verify()

        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Invalid vehicle image"
            )

        attachments.append(
            ("images", suffix, content)
        )

    for document in documents:

        content, suffix = await read_upload(
            document,
            {".pdf"}
        )

        total_size += len(content)

        if total_size > max_total_size:
            raise HTTPException(
                status_code=413,
                detail="Total attachments exceed 50 MB"
            )

        try:
            with fitz.open(
                stream=content,
                filetype="pdf"
            ) as pdf:

                if not pdf.is_pdf or pdf.needs_pass:
                    raise ValueError("Invalid PDF")

                if pdf.page_count != 1:
                    raise ValueError("Single-page PDF required")

        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Invalid, encrypted or multi-page PDF"
            )

        attachments.append(
            ("documents", suffix, content)
        )

    claim_id = generate_claim_id()

    claim = {
        "claim_id": claim_id,
        "policy_id": policy_id,
        "domain": "auto",
        "incident": {
            "date": incident_date,
            "type": incident_type,
            "description": description
        },
        "estimated_amount_eur": estimated_amount_eur,
        "reported_by": "policyholder"
    }

    if location:
        claim["incident"]["location"] = location

    # Validate the exact attachment structure before saving.
    claim["attachments"] = [
        f"{category}/attachment-{index:03d}{suffix}"
        for index, (category, suffix, _) in
        enumerate(attachments, 1)
    ]

    form_result = await run_in_threadpool(
        FormAgent().process,
        claim_data=claim,
        source_ref=f"data/claims/{claim_id}/claim.json",
        is_synthetic=False
    )

    if (
        not form_result["identity_valid"]
        or form_result["errors"]
        or form_result["validation"]["invalid_fields"]
        or form_result["validation"]["missing_fields"]
    ):
        raise HTTPException(
            status_code=400,
            detail="Claim form validation failed"
        )

    try:
        record = await run_in_threadpool(
            create_claim,
            claim,
            attachments
        )

    except Exception:
        logger.exception("Claim creation failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to save claim"
        )

    return {
        "status": "created",
        "claim_id": claim_id,
        "claim": record,
        "analysis_status": "pending",
        "form_validation": form_result["status"]
    }


# =========================================================
# DYNAMIC SUPPORTING DOCUMENTS
# =========================================================

from backend.document_repository import (
    prepare_document,
    append_document
)

from src.graph.decision_graph import invalidate_decision


def attach_document_to_claim(claim_id, content):

    with analysis_lock:

        claim = get_claim(claim_id)

        if not is_dynamic_claim(claim_id):
            raise HTTPException(
                status_code=400,
                detail="Only dynamic claims can be modified"
            )

        try:
            prepare_document(claim_id, content)

        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc)
            )

        document_result = execute_document(
            content,
            ".pdf",
            claim_id,
            claim["policy_id"]
        )

        if (
            document_result["status"] != "success"
            or not document_result["ownership_verified"]
            or document_result["errors"]
        ):
            raise HTTPException(
                status_code=422,
                detail="Document validation or identity check failed"
            )

        # Fail closed: the old result must no longer
        # be available before changing the claim.
        (RESULTS / f"{claim_id}.json").unlink(
            missing_ok=True
        )

        invalidate_decision(claim_id)

        saved = append_document(claim_id, content)

        return {
            "status": "document_added",
            "claim_id": claim_id,
            "attachment": saved["attachment"],
            "sha256": saved["sha256"],
            "document_validation": document_result["status"],
            "ownership_verified": True,
            "analysis_status": "pending"
        }


@app.post(
    "/api/claims/{claim_id}/documents",
    status_code=201
)
async def add_claim_document(
    claim_id: str,
    file: UploadFile = File(...)
):

    import fitz

    content, suffix = await read_upload(
        file, {".pdf"}
    )

    try:

        with fitz.open(
            stream=content,
            filetype="pdf"
        ) as pdf:

            if (
                not pdf.is_pdf
                or pdf.needs_pass
                or pdf.page_count != 1
            ):
                raise ValueError("Invalid PDF")

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="Invalid, encrypted or multi-page PDF"
        )

    try:

        return await run_in_threadpool(
            attach_document_to_claim,
            claim_id,
            content
        )

    except HTTPException:
        raise

    except Exception:

        logger.exception("Document attachment failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to attach document"
        )
