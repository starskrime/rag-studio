import hashlib
import logging
import os
import shutil
import time
import unicodedata
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.errors import ApiError, file_too_large
from app.models import Document, DocumentVersion, PipelineRun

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
    """A display-safe name: NFC, no directories, control characters or angle brackets, 255 chars at most."""
    base = unicodedata.normalize("NFC", name).replace("\\", "/").rsplit("/", 1)[-1]
    clean = "".join(
        c for c in base if unicodedata.category(c) != "Cc" and c not in "<>"
    )[:255]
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


def _check_ids(*ids: str) -> None:
    """Refuse an id that could be anything but one path component."""
    for part in ids:
        if part in ("", ".", "..") or "/" in part or "\\" in part:
            raise ValueError(f"unsafe id in storage path: {part!r}")


def artifact_dir_rel(kb_id: str, document_id: str, version_id: str, run_id: str) -> str:
    """The final directory of a run's partition artifacts, relative to the storage root."""
    _check_ids(kb_id, document_id, version_id, run_id)
    return f"artifacts/{kb_id}/{document_id}/{version_id}/{run_id}/partition"


def sample_dir_rel(
    kb_id: str, document_id: str, version_id: str, inputs_hash: str
) -> str:
    """The directory of a partition sample; under the document's artifact tree, so deleting the document removes it."""
    _check_ids(kb_id, document_id, version_id, inputs_hash)
    return f"artifacts/{kb_id}/{document_id}/{version_id}/samples/{inputs_hash}"


def sample_elements_file(version: DocumentVersion, inputs_hash: str) -> Path:
    """The `elements.json` of a document version's partition sample."""
    document = version.document
    rel = sample_dir_rel(
        document.knowledge_base_id, document.id, version.id, inputs_hash
    )
    return safe_path(rel) / "elements.json"


def artifact_id(run_id: str, kind: str, key: str, sha256: str) -> str:
    """Same run, kind, element key and bytes give the same id; another run gives another."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{run_id}|{kind}|{key}|{sha256}"))


def remove_documents[T](
    kb_id: str, file_paths: list[str], db_delete: Callable[[], T]
) -> T:
    """Stage document and artifact directories in trash, run db_delete, then drop them (or restore).

    Callers pass the stored kb id and `file_path` values (never ids from a URL). A crash
    between staging and the commit leaves the rows, and sweep() moves the directories back.
    """
    _check_ids(kb_id)
    root = _root().resolve()
    trash = root / "trash"
    trash.mkdir(parents=True, exist_ok=True)
    staged = []
    for file_path in file_paths:
        src = safe_path(file_path).parent
        if src.parent != root / "documents":
            raise ValueError(f"not a document directory: {file_path!r}")
        for path, name in (
            (src, src.name),
            (root / "artifacts" / kb_id / src.name, f"{src.name}.artifacts"),
        ):
            if path.exists():
                staged.append((path, trash / name))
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
    with suppress(OSError):  # rmdir only removes an empty directory
        (root / "artifacts" / kb_id).rmdir()
    return result


def sweep() -> None:
    """Create the storage layout and clear debris left by crashes."""
    root = _root()
    for sub in ("tmp", "documents", "trash", "artifacts", "runs"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    now = time.time()
    for part in (root / "tmp").glob("*.part"):
        if now - part.stat().st_mtime > PART_MAX_AGE:
            part.unlink(missing_ok=True)
            log.info("swept stale upload %s", part.name)
    with session_scope() as session:
        known = {
            doc_id: kb_id
            for doc_id, kb_id in session.execute(
                select(Document.id, Document.knowledge_base_id)
            )
        }
        runs = set(session.scalars(select(PipelineRun.id)))
    for entry in (root / "trash").iterdir():
        doc_id = entry.name.removesuffix(".artifacts")
        if doc_id in known:  # a delete died before its commit: the row wins
            target = (
                root / "artifacts" / known[doc_id] / doc_id
                if entry.name != doc_id
                else root / "documents" / doc_id
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            entry.rename(target)
            log.info("restored %s from trash", entry.name)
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
    for kb_dir in (root / "artifacts").iterdir():
        for directory in kb_dir.iterdir():
            if directory.name not in known:
                remove_tree(directory)
                log.info("swept orphan artifact directory %s", directory.name)
        with suppress(OSError):
            kb_dir.rmdir()
    for directory in (root / "runs").iterdir():
        if directory.name not in runs:
            remove_tree(directory)
            log.info("swept orphan run directory %s", directory.name)
