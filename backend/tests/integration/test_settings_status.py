"""GET /settings/status: real storage numbers, key presence only, catalog availability."""

import os

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

SECRET = "sk-test-SECRET"


def _status(monkeypatch, key: str) -> tuple[dict, str]:
    monkeypatch.setenv("OPENAI_API_KEY", key)
    get_settings.cache_clear()
    r = TestClient(app).get("/api/v1/settings/status")
    assert r.status_code == 200
    return r.json(), r.text


def test_shape_and_real_numbers(migrated_db, storage_root, monkeypatch):
    """Storage numbers equal what is on disk and limits come from Settings."""
    (storage_root / "a" / "b").mkdir(parents=True, exist_ok=True)
    (storage_root / "a" / "b" / "f.bin").write_bytes(b"x" * 1234)
    body, _ = _status(monkeypatch, "")
    s = get_settings()
    assert body["storage"]["db_bytes"] == os.stat(s.sqlite_path).st_size
    assert body["storage"]["artifacts_bytes"] >= 1234
    assert body["storage"]["free_bytes"] > 0
    assert body["limits"] == {
        "max_upload_mb": s.max_upload_mb,
        "max_pdf_pages": s.max_pdf_pages,
        "max_concurrency": s.max_concurrency,
        "max_render_dpi": s.max_render_dpi,
    }
    assert {"id", "kind", "available", "capabilities", "verified"} <= set(
        body["models"][0]
    )


def test_without_key_availability_is_unknown(migrated_db, storage_root, monkeypatch):
    """AC15: no key means configured false and every model available null."""
    body, _ = _status(monkeypatch, "")
    assert body["credentials"]["openai_api_key"] == {"configured": False}
    assert body["models"] and all(m["available"] is None for m in body["models"])


def test_with_key_no_secret_or_path_leaks(migrated_db, storage_root, monkeypatch):
    """A set key shows configured true and no key characters or absolute paths."""
    body, text = _status(monkeypatch, SECRET)
    assert body["credentials"]["openai_api_key"] == {"configured": True}
    assert all(m["available"] is True for m in body["models"])
    s = get_settings()
    for leak in ("sk-", SECRET, str(s.storage_root), s.sqlite_path):
        assert leak not in text


@pytest.fixture(autouse=True)
def _reset_settings():
    yield
    get_settings.cache_clear()
