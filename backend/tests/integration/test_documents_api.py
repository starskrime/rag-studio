import asyncio
import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from app.config import get_settings
from app.main import app

KBS = "/api/v1/knowledge-bases"
DOCS = "/api/v1/documents"
MIB = 1024 * 1024
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _upload(client, kb_id, data, name="a.pdf", mime=PDF):
    return client.post(f"{KBS}/{kb_id}/documents", files={"file": (name, data, mime)})


def _pixel_bomb():
    import pymupdf

    with pymupdf.open() as doc:
        doc.new_page(width=14400, height=14400)
        return doc.tobytes()


def _debris(root):
    """Everything left in storage besides the documents directory contents."""
    parts = list((root / "tmp").glob("*")) if (root / "tmp").exists() else []
    dirs = list((root / "documents").glob("*")) if (root / "documents").exists() else []
    return parts, dirs


def test_upload_each_format(kb_client, make_kb, storage_root, make_pdf, make_docx):
    """AC1, AC19: each format is stored byte-identical with its sha256; pages for PDF only."""
    kb = make_kb()
    cases = [
        ("a.pdf", make_pdf(3), PDF, 3),
        ("a.docx", make_docx(), DOCX, None),
        ("a.html", b"<!DOCTYPE html><html><body>x</body></html>", "text/html", None),
        ("a.txt", "héllo\n".encode(), "text/plain", None),
    ]
    for name, data, mime, pages in cases:
        r = _upload(kb_client, kb, data, name, mime)
        assert r.status_code == 202, r.text
        doc, version = r.json()["document"], r.json()["version"]
        assert doc["checksum"] == hashlib.sha256(data).hexdigest()
        assert doc["size_bytes"] == len(data)
        assert doc["page_count"] == pages
        assert doc["format"] == name.split(".")[1]
        assert doc["status"] == "uploaded"
        assert doc["active_version_id"] is None
        assert "file_path" not in doc
        assert (version["version_number"], version["status"]) == (1, "uploaded")
        stored = storage_root / "documents" / doc["id"] / f"original.{doc['format']}"
        assert stored.read_bytes() == data
    assert _debris(storage_root)[0] == []


def test_upload_without_run_creates_document_only(kb_client, make_kb, make_pdf):
    """The wizard uploads with start_run=false: version 1 exists and no run is created."""
    kb = make_kb()
    r = kb_client.post(
        f"{KBS}/{kb}/documents",
        params={"start_run": "false"},
        files={"file": ("a.pdf", make_pdf(1), PDF)},
    )
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["run_id"] is None
    assert body["version"]["version_number"] == 1
    assert kb_client.get(f"{DOCS}/{body['document']['id']}/runs").json()["items"] == []


def test_duplicate_same_kb_409_other_kb_202(kb_client, make_kb, storage_root, make_pdf):
    """AC2: identical bytes conflict inside one KB (naming the original) but not across KBs."""
    a, b = make_kb("A"), make_kb("B")
    data = make_pdf(1)
    first = _upload(kb_client, a, data).json()["document"]
    r = _upload(kb_client, a, data, "renamed.pdf")
    assert r.status_code == 409
    error = r.json()["error"]
    assert error["code"] == "duplicate_document"
    assert error["details"]["existing_document_id"] == first["id"]
    assert _upload(kb_client, b, data).status_code == 202
    assert len(list((storage_root / "documents").iterdir())) == 2
    assert _debris(storage_root)[0] == []


def test_parallel_identical_uploads_one_202_one_409(
    kb_client, make_kb, storage_root, make_pdf
):
    """AC3: two simultaneous identical uploads commit once and leave one directory."""
    kb = make_kb()
    data = make_pdf(2)
    barrier = threading.Barrier(2)

    def go(_):
        barrier.wait()
        return _upload(kb_client, kb, data).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(go, range(2)))
    assert statuses == [202, 409]
    parts, dirs = _debris(storage_root)
    assert parts == []
    assert len(dirs) == 1


@pytest.mark.parametrize(
    ("data", "name", "mime", "status", "code"),
    [
        (b"", "a.pdf", PDF, 422, "empty_file"),
        (b"%PDF-1.4 nope", "a.pdf", PDF, 422, "invalid_pdf"),
        (b"plain", "fake.pdf", "text/plain", 415, "unsupported_media_type"),
        (b"x", "a.exe", "application/octet-stream", 415, "unsupported_media_type"),
        (b"x", "a.txt", PDF, 415, "unsupported_media_type"),
        (b"%PDF-1.4", "a.txt", "text/plain", 415, "unsupported_media_type"),
        (b"\x00\x01", "a.txt", "text/plain", 422, "invalid_txt"),
        (b"not a zip", "a.docx", DOCX, 422, "invalid_docx"),
        (_pixel_bomb(), "bomb.pdf", PDF, 422, "page_too_large"),
    ],
)
def test_rejections_leave_nothing(
    kb_client, make_kb, storage_root, data, name, mime, status, code
):
    """AC4-AC6, AC20-22: a rejected upload answers its code and leaves no rows, dirs or parts."""
    kb = make_kb()
    r = _upload(kb_client, kb, data, name, mime)
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)
    assert kb_client.get(f"{KBS}/{kb}/documents").json()["total"] == 0
    assert _debris(storage_root) == ([], [])


def test_rejects_oversize_and_encrypted_and_too_many_pages(
    kb_client, make_kb, storage_root, make_pdf, monkeypatch
):
    """AC5, AC6: size cap, password and page cap are refused and cleaned up."""
    kb = make_kb()
    r = _upload(kb_client, kb, make_pdf(1, password="pw"))
    assert r.json()["error"]["code"] == "encrypted_pdf"
    monkeypatch.setenv("MAX_PDF_PAGES", "2")
    get_settings.cache_clear()
    r = _upload(kb_client, kb, make_pdf(3))
    assert r.json()["error"]["code"] == "too_many_pages"
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()
    r = _upload(kb_client, kb, b"x" * (1024 * 1024 + 1), "a.txt", "text/plain")
    assert (r.status_code, r.json()["error"]["code"]) == (413, "file_too_large")
    assert r.json()["error"]["details"] == {"size_bytes": None, "max": 1024 * 1024}
    assert _debris(storage_root) == ([], [])


def test_hostile_filenames_stored_safely(kb_client, make_kb, storage_root, make_pdf):
    """AC7: traversal, backslashes, long names and control characters never reach the path."""
    kb = make_kb()
    names = {
        "../../evil.pdf": "evil.pdf",
        "..\\..\\evil2.pdf": "evil2.pdf",
        "a" * 300 + ".pdf": None,
    }
    for n, (raw, expected) in enumerate(names.items()):
        r = _upload(kb_client, kb, make_pdf(n + 1), raw)
        assert r.status_code == 202, (raw, r.text)
        doc = r.json()["document"]
        assert "/" not in doc["filename"] and "\\" not in doc["filename"]
        assert len(doc["filename"]) <= 255
        if expected:
            assert doc["filename"] == expected
        stored = storage_root / "documents" / doc["id"] / "original.pdf"
        assert stored.is_file()
    assert not (storage_root.parent / "evil.pdf").exists()
    # httpx percent-encodes control characters, so send them raw.
    body = (
        b'--b\r\nContent-Disposition: form-data; name="file"; '
        b'filename="bad\x07\x1fname.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
        + make_pdf(9)
        + b"\r\n--b--\r\n"
    )
    r = kb_client.post(
        f"{KBS}/{kb}/documents",
        content=body,
        headers={"Content-Type": "multipart/form-data; boundary=b"},
    )
    assert r.status_code == 202, r.text
    assert r.json()["document"]["filename"] == "badname.pdf"


def test_file_route_headers_and_range(
    kb_client, make_kb, storage_root, make_pdf, make_docx
):
    """AC8: bytes match the hash, nosniff, per-format disposition, Range 206, missing 404."""
    kb = make_kb()
    pdf = make_pdf(40)
    docs = {
        "pdf": _upload(kb_client, kb, pdf).json()["document"],
        "txt": _upload(kb_client, kb, b"hi", "a.txt", "text/plain").json()["document"],
        "html": _upload(
            kb_client, kb, b"<html><body>x</body></html>", "a.html", "text/html"
        ).json()["document"],
        "docx": _upload(kb_client, kb, make_docx(), "a.docx", DOCX).json()["document"],
    }
    for fmt, doc in docs.items():
        r = kb_client.get(f"{DOCS}/{doc['id']}/file")
        assert r.status_code == 200
        assert hashlib.sha256(r.content).hexdigest() == doc["checksum"]
        assert r.headers["x-content-type-options"] == "nosniff"
        disposition = r.headers["content-disposition"].split(";")[0]
        assert disposition == ("inline" if fmt in ("pdf", "txt") else "attachment")
        assert ("content-security-policy" in r.headers) == (fmt == "html")
    assert (
        kb_client.get(f"{DOCS}/{docs['html']['id']}/file").headers[
            "content-security-policy"
        ]
        == "sandbox"
    )
    ranged = kb_client.get(
        f"{DOCS}/{docs['pdf']['id']}/file", headers={"Range": "bytes=0-99"}
    )
    assert ranged.status_code == 206
    assert ranged.content == pdf[:100]
    (storage_root / "documents" / docs["txt"]["id"] / "original.txt").unlink()
    r = kb_client.get(f"{DOCS}/{docs['txt']['id']}/file")
    assert (r.status_code, r.json()["error"]["code"]) == (404, "document_file_missing")


def test_versions_increment_and_keep_active_null(kb_client, make_kb, make_pdf):
    """AC9: each reprocess adds the next version number and never sets the active version."""
    kb = make_kb()
    doc = _upload(kb_client, kb, make_pdf(1)).json()["document"]
    for expected in (2, 3):
        r = kb_client.post(f"{DOCS}/{doc['id']}/versions")
        assert r.status_code == 201
        assert r.json()["version_number"] == expected
    detail = kb_client.get(f"{DOCS}/{doc['id']}").json()
    assert [v["version_number"] for v in detail["versions"]] == [1, 2, 3]
    assert detail["version_count"] == 3
    assert detail["latest_version"]["version_number"] == 3
    assert detail["active_version_id"] is None


def test_delete_document(kb_client, make_kb, storage_root, make_pdf):
    """AC10: delete removes the row, versions and directory; a second read is 404."""
    kb = make_kb()
    doc = _upload(kb_client, kb, make_pdf(1)).json()["document"]
    assert kb_client.delete(f"{DOCS}/{doc['id']}").status_code == 204
    assert kb_client.get(f"{DOCS}/{doc['id']}").status_code == 404
    assert kb_client.delete(f"{DOCS}/{doc['id']}").status_code == 404
    assert list((storage_root / "documents").iterdir()) == []
    assert list((storage_root / "trash").iterdir()) == []
    assert kb_client.get(f"{KBS}/{kb}/documents").json()["total"] == 0


def test_delete_kb_removes_files(kb_client, make_kb, storage_root, make_pdf):
    """AC11: deleting a KB removes its documents' files, tolerating one already missing."""
    kb, other = make_kb("A"), make_kb("B")
    first = _upload(kb_client, kb, make_pdf(1)).json()["document"]
    second = _upload(kb_client, kb, make_pdf(2)).json()["document"]
    kept = _upload(kb_client, other, make_pdf(3)).json()["document"]
    (storage_root / "documents" / first["id"] / "original.pdf").unlink()
    (storage_root / "documents" / first["id"]).rmdir()
    assert kb_client.delete(f"{KBS}/{kb}").status_code == 204
    assert not (storage_root / "documents" / second["id"]).exists()
    assert (storage_root / "documents" / kept["id"]).is_dir()
    assert kb_client.get(f"{DOCS}/{second['id']}").status_code == 404
    assert kb_client.get(f"{DOCS}/{kept['id']}").status_code == 200


def test_list_filter_search_paging(kb_client, make_kb, make_pdf):
    """List is newest first, `q` is a literal substring, status is validated, paging is stable."""
    kb = make_kb()
    names = ["100%.pdf", "a_b.pdf", "axb.pdf"]
    for n, name in enumerate(names):
        assert _upload(kb_client, kb, make_pdf(n + 1), name).status_code == 202
    url = f"{KBS}/{kb}/documents"
    page = kb_client.get(url, params={"limit": 2}).json()
    assert [d["filename"] for d in page["items"]] == ["axb.pdf", "a_b.pdf"]
    assert page["total"] == 3
    for q, expected in (("%", ["100%.pdf"]), ("_", ["a_b.pdf"]), ("AX", ["axb.pdf"])):
        found = kb_client.get(url, params={"q": q}).json()
        assert [d["filename"] for d in found["items"]] == expected
    assert kb_client.get(url, params={"status": "ready"}).json()["total"] == 0
    assert kb_client.get(url, params={"status": "uploaded"}).json()["total"] == 3
    assert kb_client.get(url, params={"status": "bogus"}).status_code == 422
    past = kb_client.get(url, params={"offset": 10}).json()
    assert (past["items"], past["total"]) == ([], 3)


def test_document_count_on_kb_routes(kb_client, make_kb, make_pdf):
    """KB list and read report document_count, updated by upload and delete."""
    kb, empty = make_kb("A"), make_kb("B")
    assert kb_client.get(f"{KBS}/{kb}").json()["document_count"] == 0
    doc = _upload(kb_client, kb, make_pdf(1)).json()["document"]
    counts = {k["id"]: k["document_count"] for k in kb_client.get(KBS).json()["items"]}
    assert counts == {kb: 1, empty: 0}
    assert kb_client.get(f"{KBS}/{kb}").json()["document_count"] == 1
    kb_client.delete(f"{DOCS}/{doc['id']}")
    assert kb_client.get(f"{KBS}/{kb}").json()["document_count"] == 0
    created = kb_client.post(KBS, json={"name": "C"}).json()
    assert created["document_count"] == 0


def test_unknown_kb_and_document_404(kb_client, make_pdf):
    """Unknown ids answer 404 with their own codes; nothing is stored."""
    missing = "00000000-0000-0000-0000-000000000000"
    r = _upload(kb_client, missing, make_pdf(1))
    assert (r.status_code, r.json()["error"]["code"]) == (
        404,
        "knowledge_base_not_found",
    )
    assert kb_client.get(f"{KBS}/{missing}/documents").status_code == 404
    assert kb_client.post(f"{KBS}/{missing}/sample-document").status_code == 404
    for call in (
        kb_client.get(f"{DOCS}/{missing}"),
        kb_client.get(f"{DOCS}/{missing}/file"),
        kb_client.post(f"{DOCS}/{missing}/versions"),
        kb_client.delete(f"{DOCS}/{missing}"),
    ):
        assert (call.status_code, call.json()["error"]["code"]) == (
            404,
            "document_not_found",
        )


@pytest.fixture
def sample_source(tmp_path, monkeypatch, make_pdf):
    """Point the example script at a local synthetic PDF; returns (pdf bytes, set_checksum)."""
    from examples import download_transformer_paper as script

    data = make_pdf(2)
    source = tmp_path / "source.pdf"
    source.write_bytes(data)
    home = tmp_path / "script_home"
    home.mkdir()
    monkeypatch.setattr(script, "URL", source.as_uri())
    monkeypatch.setattr(script, "HERE", home)

    def expect(checksum: str) -> None:
        (home / "transformer-paper.sha256").write_text(f"{checksum}  paper.pdf\n")

    expect(hashlib.sha256(data).hexdigest())
    return data, expect


def test_sample_adds_document_with_source_uri(
    kb_client, make_kb, storage_root, sample_source
):
    """AC13: the sample route stores the verified paper with its arXiv listing as source."""
    from examples.download_transformer_paper import LISTING

    data, _ = sample_source
    kb = make_kb()
    r = kb_client.post(f"{KBS}/{kb}/sample-document")
    assert r.status_code == 202, r.text
    doc = r.json()["document"]
    assert doc["filename"] == "attention-is-all-you-need.pdf"
    assert doc["source_uri"] == LISTING
    assert doc["checksum"] == hashlib.sha256(data).hexdigest()
    stored = storage_root / "documents" / doc["id"] / "original.pdf"
    assert stored.read_bytes() == data
    assert _debris(storage_root)[0] == []


def test_sample_second_call_409(kb_client, make_kb, storage_root, sample_source):
    """A second sample request conflicts and leaves one stored document."""
    kb = make_kb()
    assert kb_client.post(f"{KBS}/{kb}/sample-document").status_code == 202
    r = kb_client.post(f"{KBS}/{kb}/sample-document")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_document"
    assert len(list((storage_root / "documents").iterdir())) == 1
    assert _debris(storage_root)[0] == []


def test_sample_checksum_mismatch_502_leaves_nothing(
    kb_client, make_kb, storage_root, sample_source
):
    """A download that fails verification answers 502 and stores nothing."""
    _, expect = sample_source
    expect("0" * 64)
    r = kb_client.post(f"{KBS}/{make_kb()}/sample-document")
    assert (r.status_code, r.json()["error"]["code"]) == (
        502,
        "sample_checksum_mismatch",
    )
    assert list((storage_root / "documents").glob("*")) == []
    assert _debris(storage_root)[0] == []


def test_sample_download_failed_502(
    kb_client, make_kb, storage_root, sample_source, monkeypatch, tmp_path
):
    """An unreachable source answers 502 and stores nothing."""
    from examples import download_transformer_paper as script

    monkeypatch.setattr(script, "URL", (tmp_path / "missing.pdf").as_uri())
    r = kb_client.post(f"{KBS}/{make_kb()}/sample-document")
    assert (r.status_code, r.json()["error"]["code"]) == (502, "sample_download_failed")
    assert list((storage_root / "documents").glob("*")) == []
    assert _debris(storage_root)[0] == []


@pytest.mark.parametrize("declared", [False, True])
def test_oversize_body_is_rejected_while_streaming(
    kb_client, make_kb, storage_root, declared
):
    """C2: past the cap the server answers 413 and stops reading the body.

    The client streams 120 MiB (cap 50 MiB); only a prefix may be consumed, and a declared
    Content-Length is refused before any of the body is read.
    """
    kb = make_kb()
    chunk, total = b"x" * MIB, 120
    sent = 0

    async def body():
        nonlocal sent
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n'
        yield b"Content-Type: text/plain\r\n\r\n"
        for _ in range(total):
            sent += 1
            yield chunk
        yield b"\r\n--b--\r\n"

    async def post() -> httpx.Response:
        headers = {"Content-Type": "multipart/form-data; boundary=b"}
        if declared:
            headers["Content-Length"] = str(total * MIB)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.post(
                f"{KBS}/{kb}/documents", content=body(), headers=headers
            )

    r = asyncio.run(post())
    assert (r.status_code, r.json()["error"]["code"]) == (413, "file_too_large")
    assert r.json()["error"]["details"]["max"] == 50 * MIB
    assert sent < total
    assert _debris(storage_root) == ([], [])
