from pathlib import Path

import pytest

from app.config import get_settings
from app.ingestion import pipeline


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _registry(monkeypatch):
    """Give every test its own empty stage registry: importing fake_stages registers the fake ones."""
    monkeypatch.setattr(pipeline, "STAGES", {})


@pytest.fixture
def sqlite_env(tmp_path, monkeypatch):
    """Point the app at a temp SQLite file with fresh settings and engine caches."""
    from app.db import dispose_engine

    path = tmp_path / "app.db"
    monkeypatch.setenv("SQLITE_PATH", str(path))
    get_settings.cache_clear()
    dispose_engine()
    yield path
    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture
def make_pdf():
    """Build a tiny PDF in memory, optionally password-protected."""
    import pymupdf

    def build(pages: int = 3, password: str | None = None) -> bytes:
        with pymupdf.open() as doc:
            for n in range(pages):
                doc.new_page().insert_text((72, 72), f"page {n + 1}")
            if password:
                return doc.tobytes(
                    encryption=pymupdf.PDF_ENCRYPT_AES_256,
                    owner_pw=password,
                    user_pw=password,
                )
            return doc.tobytes()

    return build


@pytest.fixture
def make_docx():
    """Build a minimal valid DOCX zip; `extra` adds members (name -> bytes)."""
    import io
    import zipfile

    def build(extra: dict[str, bytes] | None = None) -> bytes:
        members = {
            "[Content_Types].xml": b"<Types/>",
            "word/document.xml": b"<w:document/>",
            **(extra or {}),
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, data in members.items():
                z.writestr(name, data)
        return buf.getvalue()

    return build


@pytest.fixture
def storage_root(tmp_path, monkeypatch) -> Path:
    """A temp STORAGE_ROOT wired into the settings."""
    root = tmp_path / "storage"
    monkeypatch.setenv("STORAGE_ROOT", str(root))
    get_settings.cache_clear()
    return root
