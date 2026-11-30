import os
import sqlite3
import time
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.main import app

KBS = "/api/v1/knowledge-bases"


def _upload(client, kb_id, data):
    return client.post(
        f"{KBS}/{kb_id}/documents", files={"file": ("a.pdf", data, "application/pdf")}
    )


def _empty(root) -> bool:
    return not list((root / "documents").glob("*")) and not list(
        (root / "tmp").glob("*")
    )


def test_failure_after_replace_leaves_no_dir(
    kb_client, make_kb, storage_root, make_pdf
):
    """A crash between os.replace and the commit removes the new directory and part."""
    kb = make_kb()
    client = TestClient(app, raise_server_exceptions=False)
    with patch("app.api.documents.write_with_retry", side_effect=RuntimeError("boom")):
        r = _upload(client, kb, make_pdf(1))
    assert r.status_code == 500
    assert _empty(storage_root)


def test_unexpected_validation_error_leaves_no_part(
    kb_client, make_kb, storage_root, make_pdf
):
    """I6: an error that is not an ApiError still removes the temp file."""
    client = TestClient(app, raise_server_exceptions=False)
    with patch("app.api.documents.validate", side_effect=RuntimeError("boom")):
        r = _upload(client, make_kb(), make_pdf(1))
    assert r.status_code == 500
    assert _empty(storage_root)


def test_forced_integrity_error_cleans_up(kb_client, make_kb, storage_root, make_pdf):
    """A foreign-key IntegrityError answers 404 knowledge_base_not_found and cleans up."""
    kb = make_kb()
    error = IntegrityError("insert", {}, Exception("FOREIGN KEY constraint failed"))
    with patch("app.api.documents.write_with_retry", side_effect=error):
        r = _upload(kb_client, kb, make_pdf(1))
    assert (r.status_code, r.json()["error"]["code"]) == (
        404,
        "knowledge_base_not_found",
    )
    assert _empty(storage_root)


def test_storage_oserror_is_storage_unavailable(
    kb_client, make_kb, storage_root, make_pdf
):
    """An OSError while placing the file is 500 storage_unavailable with no row or temp file."""
    kb = make_kb()
    with patch("app.storage.os.replace", side_effect=OSError("disk full")):
        r = _upload(kb_client, kb, make_pdf(1))
    assert (r.status_code, r.json()["error"]["code"]) == (500, "storage_unavailable")
    assert kb_client.get(f"{KBS}/{kb}/documents").json()["total"] == 0
    assert _empty(storage_root)


def test_held_write_lock_is_503_with_no_file(
    monkeypatch, kb_client, make_kb, storage_root, sqlite_env, make_pdf
):
    """A held write lock answers 503 database_busy and leaves no file behind."""
    from app.config import get_settings
    from app.db import dispose_engine

    kb = make_kb()
    monkeypatch.setenv("SQLITE_BUSY_TIMEOUT_MS", "100")
    monkeypatch.setenv("DB_WRITE_RETRIES", "2")
    get_settings.cache_clear()
    dispose_engine()
    lock = sqlite3.connect(sqlite_env, isolation_level=None)
    lock.execute("BEGIN IMMEDIATE")
    try:
        r = _upload(kb_client, kb, make_pdf(1))
    finally:
        lock.rollback()
        lock.close()
    assert (r.status_code, r.json()["error"]["code"]) == (503, "database_busy")
    assert _empty(storage_root)


def test_restart_keeps_documents_and_sweeps_debris(
    kb_client, make_kb, storage_root, make_pdf, caplog
):
    """AC12: a new app on the same storage keeps documents and removes old debris."""
    kb = make_kb()
    doc = _upload(kb_client, kb, make_pdf(1)).json()["document"]
    old = time.time() - 7200
    part = storage_root / "tmp" / "stale.part"
    orphan = storage_root / "documents" / "orphan"
    trash = storage_root / "trash" / "leftover"
    part.write_bytes(b"x")
    orphan.mkdir()
    trash.mkdir(parents=True)
    for path in (part, orphan):
        os.utime(path, (old, old))
    with TestClient(app) as restarted:
        assert restarted.get(f"/api/v1/documents/{doc['id']}/file").status_code == 200
    assert not part.exists()
    assert not orphan.exists()
    assert not trash.exists()
    assert {"stale.part", "orphan", "leftover"} <= {
        w for r in caplog.records for w in r.getMessage().split()
    }
    assert (storage_root / "documents" / doc["id"] / "original.pdf").is_file()
