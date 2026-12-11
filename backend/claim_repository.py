import json
import re
import shutil
import tempfile
import uuid

from pathlib import Path
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/synthetic-dataset"
CLAIMS_DIR = ROOT / "data/claims"

CLAIMS_DIR.mkdir(parents=True, exist_ok=True)

CLAIM_PATTERN = re.compile(r"CLM-NEW-[A-F0-9]{32}")


def load_policies():
    return json.loads(
        (DATA / "policies.json").read_text()
    )


def load_synthetic_claims():
    return json.loads(
        (DATA / "claims.json").read_text()
    )


def load_dynamic_claims():
    claims = []

    for directory in sorted(CLAIMS_DIR.iterdir()):

        if not CLAIM_PATTERN.fullmatch(directory.name):
            continue

        if directory.is_symlink() or not directory.is_dir():
            continue

        path = directory / "claim.json"

        if path.is_file() and not path.is_symlink():
            claim = json.loads(path.read_text())

            if claim["claim_id"] != directory.name:
                raise ValueError("Claim identifier mismatch")

            claims.append(claim)

    return claims


def load_all_claims():
    return (
        load_synthetic_claims()
        + load_dynamic_claims()
    )


def generate_claim_id():
    return "CLM-NEW-" + uuid.uuid4().hex.upper()


def is_dynamic_claim(claim_id):
    return bool(CLAIM_PATTERN.fullmatch(claim_id))


def create_claim(claim, attachments):

    claim_id = claim["claim_id"]

    if not is_dynamic_claim(claim_id):
        raise ValueError("Invalid dynamic claim identifier")

    target = CLAIMS_DIR / claim_id

    if target.exists():
        raise ValueError("Claim already exists")

    temporary = Path(
        tempfile.mkdtemp(
            prefix=".pending-",
            dir=CLAIMS_DIR
        )
    )

    try:
        (temporary / "images").mkdir()
        (temporary / "documents").mkdir()

        references = []

        for index, attachment in enumerate(attachments, 1):

            category, suffix, content = attachment

            allowed = {
                "images": {".jpg", ".jpeg", ".png", ".webp"},
                "documents": {".pdf"}
            }

            if category not in allowed:
                raise ValueError("Invalid attachment category")

            if suffix not in allowed[category]:
                raise ValueError("Invalid attachment extension")

            filename = f"attachment-{index:03d}{suffix}"
            relative = Path(category) / filename

            (temporary / relative).write_bytes(content)

            references.append(relative.as_posix())

        record = {
            **claim,
            "attachments": references,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "claim_origin": "user_created",
            "policy_context": "synthetic_demo"
        }

        (temporary / "claim.json").write_text(
            json.dumps(
                record,
                indent=2,
                ensure_ascii=False,
                allow_nan=False
            )
        )

        temporary.rename(target)

        return record

    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
