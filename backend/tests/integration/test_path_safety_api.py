import os
from urllib.parse import quote

import pytest

PDF = "application/pdf"
PAYLOADS = [
    "../../etc/passwd",
    "..%2f..%2fx",
    "%2e%2e/x",
    "/etc/passwd",
    "a%00b",
    "a\x00.pdf",
    "x\\..\\y",
]
ROUTES = [
    ("GET", "/api/v1/artifacts/{p}"),
    ("GET", "/api/v1/documents/{p}"),
    ("GET", "/api/v1/documents/{p}/file"),
    ("DELETE", "/api/v1/documents/{p}"),
    ("GET", "/api/v1/experiments/{p}/export?format=csv"),
    ("GET", "/api/v1/experiments/x/export?format={p}"),
    ("GET", "/api/v1/pipeline-runs/{p}"),
]


def _tree(root):
    return sorted(
        os.path.join(d, n) for d, dirs, files in os.walk(root) for n in dirs + files
    )


@pytest.mark.parametrize("payload", PAYLOADS)
def test_traversal_ids_never_reach_the_filesystem(kb_client, storage_root, payload):
    """Hostile ids on file and export routes answer the shared 4xx envelope and touch nothing outside the storage root."""
    sentinel = storage_root.parent / "sentinel.txt"
    sentinel.write_text("canary-sentinel")
    before = _tree(storage_root.parent)
    for method, route in ROUTES:
        r = kb_client.request(method, route.format(p=quote(payload, safe="%")))
        assert r.status_code in (400, 404, 422), (method, route, r.status_code)
        assert "code" in r.json()["error"]
        assert str(sentinel) not in r.text and "canary-sentinel" not in r.text
    assert sentinel.read_text() == "canary-sentinel"
    assert _tree(storage_root.parent) == before


@pytest.mark.parametrize("raw", ["<img src=x onerror=alert(1)>.pdf", "a\x00b.pdf"])
def test_hostile_upload_names_are_sanitized_or_rejected(
    kb_client, make_kb, storage_root, make_pdf, raw
):
    """HTML and NUL filenames are stored without <, >, slashes or NUL under documents/<id>/, or rejected 422."""
    kb = make_kb()
    body = (
        b'--b\r\nContent-Disposition: form-data; name="file"; filename="'
        + raw.encode()
        + b'"\r\nContent-Type: application/pdf\r\n\r\n'
        + make_pdf(1)
        + b"\r\n--b--\r\n"
    )
    r = kb_client.post(
        f"/api/v1/knowledge-bases/{kb}/documents",
        content=body,
        headers={"Content-Type": "multipart/form-data; boundary=b"},
    )
    if r.status_code == 422:
        return
    assert r.status_code == 202, r.text
    doc = r.json()["document"]
    name = kb_client.get(f"/api/v1/documents/{doc['id']}").json()["filename"]
    assert not set(name) & set("<>/\\\0")
    assert (storage_root / "documents" / doc["id"] / "original.pdf").is_file()
