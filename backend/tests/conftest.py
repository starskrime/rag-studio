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
def _clear_search_rate():
    """The search rate window is process state; no test inherits another's searches."""
    from app.retrieval import search

    search._search_times.clear()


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
def make_layout_pdf():
    """Write a one-page letter PDF with a red rectangle at (100,100)-(200,160) pt and text, for geometry tests."""
    import pymupdf

    def build(
        path: Path,
        rotation: int = 0,
        cropbox: tuple[float, float, float, float] | None = None,
        with_image_and_table: bool = False,
    ) -> Path:
        with pymupdf.open() as doc:
            page = doc.new_page(width=612, height=792)
            page.draw_rect(pymupdf.Rect(100, 100, 200, 160), fill=(1, 0, 0))
            page.insert_text((72, 72), "Layout fixture heading", fontsize=18)
            if with_image_and_table:
                pix = pymupdf.Pixmap(
                    pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 180), False
                )
                pix.set_rect(pix.irect, (40, 90, 200))
                pix.set_rect(pymupdf.IRect(60, 40, 240, 140), (250, 200, 30))
                page.insert_image(pymupdf.Rect(72, 240, 372, 420), pixmap=pix)
                page.insert_text(
                    (72, 440), "Figure 1: A synthetic picture.", fontsize=10
                )
                page.insert_text((72, 480), "Table 1: A synthetic table.", fontsize=10)
                for r in range(4):
                    for c in range(3):
                        cell = pymupdf.Rect(
                            72 + c * 100, 490 + r * 24, 172 + c * 100, 514 + r * 24
                        )
                        page.draw_rect(cell, width=0.8)
                        page.insert_text(
                            (cell.x0 + 6, cell.y1 - 8), f"r{r}c{c}", fontsize=10
                        )
            if cropbox:
                page.set_cropbox(pymupdf.Rect(*cropbox))
            page.set_rotation(rotation)
            doc.save(path)
        return path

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
