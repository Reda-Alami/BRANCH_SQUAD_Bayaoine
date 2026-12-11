import hashlib
import json
import os
import tempfile
import uuid

from datetime import datetime, timezone
from pathlib import Path

from backend.claim_repository import (
    CLAIMS_DIR,
    is_dynamic_claim
)


def prepare_document(claim_id, content):

    if not is_dynamic_claim(claim_id):
        raise ValueError("Only dynamic claims can be modified")

    directory = CLAIMS_DIR / claim_id

    if directory.is_symlink() or not directory.is_dir():
        raise FileNotFoundError("Claim not found")

    manifest = directory / "claim.json"

    if manifest.is_symlink() or not manifest.is_file():
        raise FileNotFoundError("Claim manifest not found")

    claim = json.loads(manifest.read_text())

    if claim["claim_id"] != claim_id:
        raise ValueError("Claim identity mismatch")

    references = claim.get("attachments", [])

    documents = [
        ref for ref in references
        if Path(ref).suffix.lower() == ".pdf"
    ]

    if len(documents) >= 5:
        raise ValueError("Maximum 5 documents per claim")

    digest = hashlib.sha256(content).hexdigest()

    total_size = len(content)

    for reference in references:

        path = (directory / reference).resolve()

        if not path.is_relative_to(directory.resolve()):
            raise ValueError("Invalid attachment path")

        if not path.is_file():
            raise ValueError("Existing attachment missing")

        total_size += path.stat().st_size

        if path.suffix.lower() == ".pdf":

            existing = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()

            if existing == digest:
                raise ValueError("Duplicate document")

    if total_size > 50 * 1024 * 1024:
        raise ValueError("Total attachments exceed 50 MB")

    return claim, digest


def append_document(claim_id, content):

    claim, digest = prepare_document(claim_id, content)

    directory = CLAIMS_DIR / claim_id
    documents = directory / "documents"

    if documents.is_symlink() or not documents.is_dir():
        raise ValueError("Invalid document directory")

    filename = (
        "attachment-" + uuid.uuid4().hex + ".pdf"
    )

    reference = f"documents/{filename}"
    destination = documents / filename

    updated = {
        **claim,
        "attachments": [
            *claim.get("attachments", []),
            reference
        ],
        "updated_at": datetime.now(
            timezone.utc
        ).isoformat()
    }

    temporary = None

    try:

        with destination.open("xb") as file:
            file.write(content)

        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=directory,
            prefix=".claim-",
            suffix=".tmp",
            delete=False
        ) as file:

            temporary = Path(file.name)

            json.dump(
                updated,
                file,
                indent=2,
                ensure_ascii=False,
                allow_nan=False
            )

        os.replace(
            temporary,
            directory / "claim.json"
        )

    except Exception:

        destination.unlink(missing_ok=True)

        if temporary:
            temporary.unlink(missing_ok=True)

        raise

    return {
        "claim": updated,
        "attachment": reference,
        "sha256": digest
    }
