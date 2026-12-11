import json
import uuid

from datetime import date, timedelta
from urllib.request import Request, urlopen
from urllib.error import HTTPError


BASE_URL = "http://127.0.0.1:8000"


def get_json(path):
    with urlopen(
        BASE_URL + path,
        timeout=60
    ) as response:
        return json.load(response)


def get_claim_ids():
    claims = get_json("/api/claims")

    if isinstance(claims, dict):
        claims = claims["claims"]

    return {c["claim_id"] for c in claims}


def submit_claim(fields, attachment=None):

    boundary = uuid.uuid4().hex
    parts = []

    for name, value in fields.items():

        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n'
            f"\r\n{value}\r\n"
        .encode("utf-8"))

    if attachment:

        field, filename, content_type, content = attachment

        header = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; '
            f'name="{field}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        )

        parts.append(
            header.encode("utf-8") + content + b"\r\n"
        )

    parts.append(
        f"--{boundary}--\r\n".encode("utf-8")
    )

    req = Request(
        BASE_URL + "/api/claims",
        data=b"".join(parts),
        headers={
            "Content-Type":
                f"multipart/form-data; boundary={boundary}"
        },
        method="POST"
    )

    try:

        with urlopen(req, timeout=60) as response:
            return response.status, response.read().decode()

    except HTTPError as error:

        return error.code, error.read().decode()


base = {
    "policy_id": "POL-SYN-AUTO-001",
    "incident_type": "collision",
    "incident_date": date.today().isoformat(),
    "description": "Vehicle damaged during parking.",
    "estimated_amount_eur": "1850",
    "location": "Fes"
}


tests = [
    (
        "Unknown policy",
        {"policy_id": "POL-INVALID-999"},
        None
    ),
    (
        "Negative amount",
        {"estimated_amount_eur": "-500"},
        None
    ),
    (
        "Future incident date",
        {
            "incident_date":
                (date.today() + timedelta(days=30)).isoformat()
        },
        None
    ),
    (
        "Invalid date",
        {"incident_date": "2026-99-99"},
        None
    ),
    (
        "Empty description",
        {"description": ""},
        None
    ),
    (
        "Invalid incident type",
        {"incident_type": "unknown_invalid_type"},
        None
    ),
    (
        "Invalid JPG",
        {},
        (
            "images",
            "fake.jpg",
            "image/jpeg",
            b"This is not an image."
        )
    ),
    (
        "Invalid PDF",
        {},
        (
            "documents",
            "fake.pdf",
            "application/pdf",
            b"This is not a PDF."
        )
    )
]


print("=" * 65)
print("VERICLAIM - INPUT VALIDATION TESTS")
print("=" * 65)

before = get_claim_ids()

passed = 0
failed = 0

for index, (name, changes, attachment) in enumerate(tests, 1):

    fields = {**base, **changes}

    status, body = submit_claim(fields, attachment)

    if (
        status in {400, 404, 413, 415, 422}
        and (
            index == 1
            or "Unknown insurance policy" not in body
        )
    ):

        print(f"\n[PASS] T{index:02d} - {name}")
        print("HTTP:", status)
        print("Response:", body[:500])

        passed += 1

    else:

        print(f"\n[FAIL] T{index:02d} - {name}")
        print("HTTP:", status)
        print("Response:", body[:500])

        failed += 1


after = get_claim_ids()

print("\n" + "=" * 65)
print("FINAL RESULTS")
print("=" * 65)

print("Passed:", passed)
print("Failed:", failed)
print("Claims before:", len(before))
print("Claims after:", len(after))

assert before == after, "Unexpected claim creation"

print("[PASS] No invalid claims persisted")

assert failed == 0, "Some validation tests failed"

print("[PASS] All input validation tests")
print("=" * 65)
