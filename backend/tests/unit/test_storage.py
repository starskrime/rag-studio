import hashlib
import io
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from starlette.datastructures import UploadFile

from app import storage
from app.db import get_engine, session_scope
from app.errors import ApiError
from app.models import Base, Document, KnowledgeBase

MIB = 1024 * 1024


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    """An empty storage root wired into the settings."""
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "storage"))
    storage.get_settings.cache_clear()
    return tmp_path / "storage"


def _upload(data: bytes, size: int | None = None) -> UploadFile:
    return UploadFile(io.BytesIO(data), size=size, filename="a.pdf")


def _age(path: Path, seconds: int) -> None:
    old = time.time() - seconds
    os.utime(path, (old, old))


def test_safe_path_rejects_escapes(root, tmp_path):
    """safe_path refuses `..`, absolute paths and symlinked components."""
    (root / "documents").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "documents" / "link").symlink_to(outside)
    assert storage.safe_path("documents/a/original.pdf") == (
        root.resolve() / "documents/a/original.pdf"
    )
    for bad in ("../x", "documents/../../x", "/etc/passwd", "documents/link/x.pdf"):
        with pytest.raises(ValueError):
            storage.safe_path(bad)


@pytest.mark.parametrize(
    ("name", "ext", "expected"),
    [
        ("../../evil.pdf", "pdf", "evil.pdf"),
        ("..\\x\\a.pdf", "pdf", "a.pdf"),
        ("a\x00b\x1f\x7f.pdf", "pdf", "ab.pdf"),
        ("a" * 300, "pdf", "a" * 255),
        ("", "pdf", "document.pdf"),
        ("/", "txt", "document.txt"),
        ("café.pdf", "pdf", "café.pdf"),
    ],
)
def test_sanitize_filename_cases(name, ext, expected):
    """Display names lose directories and control characters, cap at 255, and are NFC."""
    assert storage.sanitize_filename(name, ext) == expected


def test_save_stream_hashes_and_counts(root):
    """The part file holds the bytes; the hash and size match them."""
    data = os.urandom(MIB * 2 + 123)
    tmp, digest, size = storage.save_stream(_upload(data), 10 * MIB)
    assert tmp.parent == root / "tmp" and tmp.suffix == ".part"
    assert tmp.read_bytes() == data
    assert digest == hashlib.sha256(data).hexdigest()
    assert size == len(data)


def test_save_stream_over_cap_removes_part(root):
    """A stream past the cap is a 413 with unknown size and leaves no .part file."""
    with pytest.raises(ApiError) as exc:
        storage.save_stream(_upload(b"x" * (MIB + 1)), MIB)
    assert (exc.value.status_code, exc.value.code) == (413, "file_too_large")
    assert exc.value.details == {"size_bytes": None}
    assert list((root / "tmp").glob("*")) == []


def test_save_stream_content_length_precheck(root):
    """A known size over the cap is a 413 reporting it, before anything is written."""
    with pytest.raises(ApiError) as exc:
        storage.save_stream(_upload(b"x", size=MIB + 1), MIB)
    assert exc.value.status_code == 413
    assert exc.value.details == {"size_bytes": MIB + 1}
    assert list((root / "tmp").glob("*")) == []


def test_save_stream_unwritable_root_is_storage_unavailable(root):
    """An OSError from the filesystem becomes a 500 storage_unavailable."""
    root.parent.mkdir(parents=True, exist_ok=True)
    root.write_text("a file where the root directory should be")
    with pytest.raises(ApiError) as exc:
        storage.save_stream(_upload(b"x"), MIB)
    assert (exc.value.status_code, exc.value.code) == (500, "storage_unavailable")


def test_remove_documents_restores_on_db_failure(root):
    """A failing db_delete puts the directory back and re-raises."""
    doc = root / "documents" / "d1"
    doc.mkdir(parents=True)
    (doc / "original.pdf").write_bytes(b"pdf")

    def fail() -> None:
        assert not doc.exists()  # staged in trash while the DB work runs
        raise RuntimeError("db down")

    with pytest.raises(RuntimeError):
        storage.remove_documents(["d1"], fail)
    assert (doc / "original.pdf").read_bytes() == b"pdf"
    assert list((root / "trash").iterdir()) == []


def test_remove_documents_deletes_on_success(root):
    """On success the directory is gone and db_delete's result is returned."""
    (root / "documents" / "d1").mkdir(parents=True)
    assert storage.remove_documents(["d1"], lambda: 7) == 7
    assert not (root / "documents" / "d1").exists()
    assert list((root / "trash").iterdir()) == []


def test_remove_documents_missing_dir_ok(root):
    """A document whose directory was never created is not an error."""
    assert storage.remove_documents(["never-created"], lambda: "ok") == "ok"


def test_sweep_removes_old_parts_trash_orphans_keeps_referenced_and_young(
    root, sqlite_env
):
    """Sweep clears stale debris only: old parts, trash and old unreferenced dirs."""
    Base.metadata.create_all(get_engine())
    now = datetime.now(UTC)
    with session_scope(write=True) as session:
        session.add(
            KnowledgeBase(
                id="kb", name="n", name_key="n", created_at=now, updated_at=now
            )
        )
        session.flush()  # the KB row first: no relationship orders the inserts
        session.add(
            Document(
                id="kept", knowledge_base_id="kb", filename="a.pdf", format="pdf",
                checksum="c", size_bytes=1, page_count=1,
                file_path="documents/kept/original.pdf", status="uploaded",
                created_at=now, updated_at=now,
            )
        )  # fmt: skip
    for sub in ("tmp", "trash", "documents"):
        (root / sub).mkdir(parents=True)
    old_part, young_part = root / "tmp/old.part", root / "tmp/young.part"
    old_part.write_bytes(b"x")
    young_part.write_bytes(b"x")
    _age(old_part, 2 * 3600)
    (root / "trash/gone").mkdir()
    for name in ("kept", "orphan-old", "orphan-young"):
        (root / "documents" / name).mkdir()
    for name in ("kept", "orphan-old"):
        _age(root / "documents" / name, 3600)

    storage.sweep()

    assert not old_part.exists() and young_part.exists()
    assert list((root / "trash").iterdir()) == []
    assert (root / "documents/kept").exists()
    assert not (root / "documents/orphan-old").exists()
    assert (root / "documents/orphan-young").exists()


def test_sweep_creates_missing_directories(root, sqlite_env):
    """On a fresh volume sweep creates tmp, documents and trash."""
    Base.metadata.create_all(get_engine())
    storage.sweep()
    assert {p.name for p in root.iterdir()} == {"tmp", "documents", "trash"}
