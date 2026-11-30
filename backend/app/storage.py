import hashlib
import logging
import os
import shutil
import time
import unicodedata
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.errors import ApiError, file_too_large
from app.models import Document

log = logging.getLogger(__name__)

CHUNK = 1024 * 1024
PART_MAX_AGE = 3600  # seconds; an upload older than this was abandoned
ORPHAN_MIN_AGE = 600  # seconds; younger dirs may sit between os.replace and the insert


def _root() -> Path:
    return Path(get_settings().storage_root)


def safe_path(rel: str) -> Path:
    """Resolve a stored relative path under the storage root, refusing any escape."""
    root = _root().resolve()
    parts = Path(rel).parts
    if Path(rel).is_absolute() or ".." in parts:
        raise ValueError(f"unsafe storage path: {rel!r}")
    current = root
    for part in parts:
        current /= part
        if current.is_symlink():
            raise ValueError(f"symlink in storage path: {rel!r}")
    return current


def sanitize_filename(name: str, ext: str) -> str:
    """A display-safe name: NFC, no directories or control characters, 255 chars at most."""
    base = unicodedata.normalize("NFC", name).replace("\\", "/").rsplit("/", 1)[-1]
    clean = "".join(c for c in base if unicodedata.category(c) != "Cc")[:255]
    return clean or f"document.{ext}"


def storage_unavailable() -> ApiError:
    return ApiError("storage_unavailable", "The file store is unavailable", 500)


@contextmanager
def temp_part() -> Iterator[Path]:
    """A fresh tmp/<uuid>.part path, removed on exit whatever happens inside."""
    part = _root() / "tmp" / f"{uuid.uuid4()}.part"
    try:
        part.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise storage_unavailable() from exc
    try:
        yield part
    finally:
        part.unlink(missing_ok=True)


def save_stream(upload: UploadFile, part: Path, max_bytes: int) -> tuple[str, int]:
    """Copy an upload into `part` while hashing; return its sha256 hex and size."""
    digest = hashlib.sha256()
    size = 0
    try:
        with part.open("wb") as out:
            while chunk := upload.file.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise file_too_large()
                digest.update(chunk)
                out.write(chunk)
    except OSError as exc:
        raise storage_unavailable() from exc
    return digest.hexdigest(), size


def place(part: Path, rel: str) -> None:
    """Move a finished temp file to its final relative path, creating its directory."""
    target = safe_path(rel)
    try:
        target.parent.mkdir(parents=True)
        os.replace(part, target)
    except OSError as exc:
        raise storage_unavailable() from exc


def remove_tree(path: Path) -> None:
    """Remove a directory tree; a failure is logged because the next sweep retries."""
    try:
        shutil.rmtree(path)
    except OSError:
        log.exception("could not remove %s", path)


def remove_documents[T](file_paths: list[str], db_delete: Callable[[], T]) -> T:
    """Stage document directories in trash, run db_delete, then drop them (or restore).

    Callers pass stored `file_path` values (never ids from a URL). A crash between staging
    and the commit leaves the row, and sweep() moves the directory back from trash.
    """
    root = _root().resolve()
    trash = root / "trash"
    trash.mkdir(parents=True, exist_ok=True)
    staged = []
    for file_path in file_paths:
        src = safe_path(file_path).parent
        if src.parent != root / "documents":
            raise ValueError(f"not a document directory: {file_path!r}")
        if src.exists():
            staged.append((src, trash / src.name))
    for src, dst in staged:
        src.rename(dst)
    try:
        result = db_delete()
    except BaseException:
        for src, dst in staged:
            dst.rename(src)
        raise
    for _, dst in staged:
        remove_tree(dst)
    return result


def sweep() -> None:
    """Create the storage layout and clear debris left by crashes."""
    root = _root()
    for sub in ("tmp", "documents", "trash"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    now = time.time()
    for part in (root / "tmp").glob("*.part"):
        if now - part.stat().st_mtime > PART_MAX_AGE:
            part.unlink(missing_ok=True)
            log.info("swept stale upload %s", part.name)
    with session_scope() as session:
        known = set(session.scalars(select(Document.id)))
    for entry in (root / "trash").iterdir():
        if entry.name in known:  # a delete died before its commit: the row wins
            entry.rename(root / "documents" / entry.name)
            log.info("restored document directory %s from trash", entry.name)
        else:
            remove_tree(entry)
            log.info("swept trash %s", entry.name)
    for directory in (root / "documents").iterdir():
        if (
            directory.name not in known
            and now - directory.stat().st_mtime > ORPHAN_MIN_AGE
        ):
            remove_tree(directory)
            log.info("swept orphan document directory %s", directory.name)
