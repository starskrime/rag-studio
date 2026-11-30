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


def _upload(data: bytes) -> UploadFile:
    return UploadFile(io.BytesIO(data), filename="a.pdf")


def _age(path: Path, seconds: int) -> None:
    old = time.time() - seconds
    os.utime(path, (old, old))


def test_safe_path_rejects_escapes(storage_root, tmp_path):
    """safe_path refuses `..`, absolute paths and symlinked components."""
    (storage_root / "documents").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (storage_root / "documents" / "link").symlink_to(outside)
    assert storage.safe_path("documents/a/original.pdf") == (
        storage_root.resolve() / "documents/a/original.pdf"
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


def test_save_stream_hashes_and_counts(storage_root):
    """The part file holds the bytes; the hash and size match them."""
    data = os.urandom(MIB * 2 + 123)
    with storage.temp_part() as part:
        digest, size = storage.save_stream(_upload(data), part, 10 * MIB)
        assert part.parent == storage_root / "tmp" and part.suffix == ".part"
        assert part.read_bytes() == data
    assert digest == hashlib.sha256(data).hexdigest()
    assert size == len(data)


def test_save_stream_over_cap_is_413_with_max_and_part_is_removed(storage_root):
    """A stream past the cap is a 413 whose details carry the limit; no .part file stays."""
    with pytest.raises(ApiError) as exc, storage.temp_part() as part:
        storage.save_stream(_upload(b"x" * (MIB + 1)), part, MIB)
    assert (exc.value.status_code, exc.value.code) == (413, "file_too_large")
    assert exc.value.details == {"size_bytes": None, "max": 50 * MIB}
    assert list((storage_root / "tmp").glob("*")) == []


def test_temp_part_is_removed_after_any_exception(storage_root):
    """I6: whatever the body raises, the part file is gone afterwards."""
    with pytest.raises(RuntimeError), storage.temp_part() as part:
        part.write_bytes(b"x")
        raise RuntimeError("unexpected")
    assert list((storage_root / "tmp").glob("*")) == []


def test_unwritable_root_is_storage_unavailable(storage_root):
    """An OSError from the filesystem becomes a 500 storage_unavailable."""
    storage_root.parent.mkdir(parents=True, exist_ok=True)
    storage_root.write_text("a file where the root directory should be")
    with pytest.raises(ApiError) as exc, storage.temp_part():
        pass
    assert (exc.value.status_code, exc.value.code) == (500, "storage_unavailable")


def test_remove_documents_restores_on_db_failure(storage_root):
    """A failing db_delete puts the directory back and re-raises."""
    doc = storage_root / "documents" / "d1"
    doc.mkdir(parents=True)
    (doc / "original.pdf").write_bytes(b"pdf")

    def fail() -> None:
        assert not doc.exists()  # staged in trash while the DB work runs
        raise RuntimeError("db down")

    with pytest.raises(RuntimeError):
        storage.remove_documents(["documents/d1/original.pdf"], fail)
    assert (doc / "original.pdf").read_bytes() == b"pdf"
    assert list((storage_root / "trash").iterdir()) == []


def test_remove_documents_deletes_on_success(storage_root):
    """On success the directory is gone and db_delete's result is returned."""
    (storage_root / "documents" / "d1").mkdir(parents=True)
    assert storage.remove_documents(["documents/d1/original.pdf"], lambda: 7) == 7
    assert not (storage_root / "documents" / "d1").exists()
    assert list((storage_root / "trash").iterdir()) == []


def test_remove_documents_missing_dir_ok(storage_root):
    """A document whose directory was never created is not an error."""
    assert storage.remove_documents(["documents/x/original.pdf"], lambda: "ok") == "ok"


@pytest.mark.parametrize(
    "bad", ["documents/original.pdf", "other/d1/original.pdf", "."]
)
def test_remove_documents_refuses_paths_outside_a_document_directory(storage_root, bad):
    """C1 belt and braces: only documents/<id>/<file> can ever be staged."""
    (storage_root / "documents").mkdir(parents=True)
    with pytest.raises(ValueError):
        storage.remove_documents([bad], lambda: None)
    assert (storage_root / "documents").is_dir()


def test_sweep_removes_old_parts_trash_orphans_keeps_referenced_and_young(
    storage_root, sqlite_env
):
    """Sweep clears stale debris only and restores trash whose row still exists."""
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
        (storage_root / sub).mkdir(parents=True)
    old_part, young_part = (
        storage_root / "tmp/old.part",
        storage_root / "tmp/young.part",
    )
    old_part.write_bytes(b"x")
    young_part.write_bytes(b"x")
    _age(old_part, 2 * 3600)
    (storage_root / "trash/gone").mkdir()
    (storage_root / "trash/kept").mkdir()  # a delete that died before its commit
    (storage_root / "trash/kept/original.pdf").write_bytes(b"pdf")
    for name in ("orphan-old", "orphan-young"):
        (storage_root / "documents" / name).mkdir()
    _age(storage_root / "documents/orphan-old", 3600)

    storage.sweep()

    assert not old_part.exists() and young_part.exists()
    assert list((storage_root / "trash").iterdir()) == []
    assert (storage_root / "documents/kept/original.pdf").read_bytes() == b"pdf"
    assert not (storage_root / "documents/orphan-old").exists()
    assert (storage_root / "documents/orphan-young").exists()


def test_sweep_creates_missing_directories(storage_root, sqlite_env):
    """On a fresh volume sweep creates tmp, documents and trash."""
    Base.metadata.create_all(get_engine())
    storage.sweep()
    assert {p.name for p in storage_root.iterdir()} == {"tmp", "documents", "trash"}
