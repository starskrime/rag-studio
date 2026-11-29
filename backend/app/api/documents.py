import asyncio
import logging
import os
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.knowledge_bases import get_kb_or_404
from app.config import get_settings
from app.db import get_session, like_contains, session_scope, write_with_retry
from app.errors import ApiError
from app.models import Document, DocumentVersion
from app.storage import (
    remove_documents,
    safe_path,
    sanitize_filename,
    save_stream,
)
from app.validation import resolve_format, validate
from examples import download_transformer_paper as sample

log = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])

Status = Literal["uploaded", "processing", "ready", "failed"]
# format -> (media type, content disposition); html and docx never render inline.
_SERVED = {
    "pdf": ("application/pdf", "inline"),
    "txt": ("text/plain", "inline"),
    "html": ("text/html", "attachment"),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "attachment",
    ),
}


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_number: int
    status: Status


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    knowledge_base_id: str
    filename: str
    format: str
    checksum: str
    size_bytes: int
    page_count: int | None
    source_uri: str | None
    status: Status
    active_version_id: str | None
    version_count: int
    latest_version: VersionOut
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="before")
    @classmethod
    def _from_document(cls, doc: object) -> object:
        """Read an ORM Document, adding the version summary from its loaded versions."""
        if not isinstance(doc, Document):
            return doc
        return {
            **{f: getattr(doc, f) for f in cls.model_fields if hasattr(doc, f)},
            "version_count": len(doc.versions),
            "latest_version": doc.versions[-1],
        }


class DocumentDetail(DocumentOut):
    versions: list[VersionOut]


class DocumentCreated(BaseModel):
    document: DocumentOut
    version: VersionOut


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int
    limit: int
    offset: int


def get_document_or_404(session: Session, doc_id: str) -> Document:
    doc = session.get(Document, doc_id)
    if doc is None:
        raise ApiError("document_not_found", "Document not found", 404)
    return doc


def add_document(
    kb_id: str,
    tmp_path: Path,
    fmt: str,
    filename: str,
    checksum: str,
    size: int,
    page_count: int | None,
    source_uri: str | None,
) -> DocumentCreated:
    """Move a validated temp file into place and record it with version 1.

    Takes ownership of tmp_path; on any failure no file or directory is left behind.
    """
    now = datetime.now(UTC)
    doc = Document(
        id=str(uuid.uuid4()),
        knowledge_base_id=kb_id,
        filename=filename,
        format=fmt,
        checksum=checksum,
        size_bytes=size,
        page_count=page_count,
        source_uri=source_uri,
        status="uploaded",
        created_at=now,
        updated_at=now,
    )
    doc.file_path = f"documents/{doc.id}/original.{fmt}"
    doc.versions = [
        DocumentVersion(version_number=1, status="uploaded", created_at=now)
    ]
    target = safe_path(doc.file_path)
    committed = False

    def insert(session: Session) -> DocumentCreated:
        session.add(doc)
        session.flush()
        return DocumentCreated(
            document=DocumentOut.model_validate(doc),
            version=VersionOut.model_validate(doc.versions[0]),
        )

    try:
        try:
            target.parent.mkdir(parents=True)
            os.replace(tmp_path, target)
        except OSError as exc:
            raise ApiError(
                "storage_unavailable", "The file store is unavailable", 500
            ) from exc
        result = write_with_retry(insert)
        committed = True
        return result
    except IntegrityError as exc:
        # SQLite names the violated columns, not the constraint.
        if "documents.checksum" not in str(exc.orig):
            raise ApiError(
                "knowledge_base_not_found", "Knowledge base not found", 404
            ) from exc
        with session_scope() as session:
            existing = session.scalar(
                select(Document.id).where(
                    Document.knowledge_base_id == kb_id, Document.checksum == checksum
                )
            )
        raise ApiError(
            "duplicate_document",
            "This file already exists in the knowledge base",
            409,
            {"existing_document_id": existing},
        ) from exc
    finally:
        tmp_path.unlink(missing_ok=True)
        if not committed:
            # A failure here is picked up by the next startup sweep.
            shutil.rmtree(target.parent, ignore_errors=True)


@router.post("/knowledge-bases/{kb_id}/documents", status_code=201)
def upload_document(kb_id: str, file: UploadFile) -> DocumentCreated:
    with session_scope() as session:
        get_kb_or_404(session, kb_id)
    raw_name = file.filename or ""
    fmt = resolve_format(file.content_type, raw_name)
    tmp_path, checksum, size = save_stream(
        file, get_settings().max_upload_mb * 1024 * 1024
    )
    try:
        page_count = validate(tmp_path, fmt)
    except ApiError:
        tmp_path.unlink(missing_ok=True)
        raise
    return add_document(
        kb_id,
        tmp_path,
        fmt,
        sanitize_filename(raw_name, fmt),
        checksum,
        size,
        page_count,
        None,
    )


@router.post("/knowledge-bases/{kb_id}/sample-document", status_code=201)
async def add_sample_document(kb_id: str) -> DocumentCreated:
    with session_scope() as session:
        get_kb_or_404(session, kb_id)
    tmp_path = Path(get_settings().storage_root) / "tmp" / f"{uuid.uuid4()}.part"
    code = await asyncio.to_thread(sample.main, ["--out", str(tmp_path)])
    if code:
        failures = {
            1: ("sample_checksum_mismatch", "The downloaded paper failed verification"),
            2: ("sample_download_failed", "The paper could not be downloaded"),
        }
        raise ApiError(*failures[code], 502)
    try:
        page_count = await asyncio.to_thread(validate, tmp_path, "pdf")
    except ApiError:
        tmp_path.unlink(missing_ok=True)
        raise
    return await asyncio.to_thread(
        add_document,
        kb_id,
        tmp_path,
        "pdf",
        "attention-is-all-you-need.pdf",
        sample.sha256_of(tmp_path),
        tmp_path.stat().st_size,
        page_count,
        sample.LISTING,
    )


@router.get("/knowledge-bases/{kb_id}/documents")
def list_documents(
    kb_id: str,
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str, Query(max_length=255)] = "",
    status: Status | None = None,
) -> DocumentPage:
    get_kb_or_404(session, kb_id)
    query = select(Document).where(Document.knowledge_base_id == kb_id)
    if q:
        query = query.where(like_contains(Document.filename, q))
    if status:
        query = query.where(Document.status == status)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.options(selectinload(Document.versions))
        .order_by(Document.created_at.desc(), Document.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return DocumentPage(
        items=[DocumentOut.model_validate(r) for r in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.get("/documents/{doc_id}")
def read_document(
    doc_id: str, session: Annotated[Session, Depends(get_session)]
) -> DocumentDetail:
    return DocumentDetail.model_validate(get_document_or_404(session, doc_id))


@router.get("/documents/{doc_id}/file")
def read_document_file(
    doc_id: str, session: Annotated[Session, Depends(get_session)]
) -> FileResponse:
    doc = get_document_or_404(session, doc_id)
    path = safe_path(doc.file_path)
    if not path.is_file():
        log.error("original file missing for document %s", doc.id)
        raise ApiError("document_file_missing", "The original file is missing", 404)
    media_type, disposition = _SERVED[doc.format]
    headers = {"X-Content-Type-Options": "nosniff"}
    if doc.format == "html":
        headers["Content-Security-Policy"] = "sandbox"
    return FileResponse(
        path,
        media_type=media_type,
        filename=doc.filename,
        content_disposition_type=disposition,
        headers=headers,
    )


@router.post("/documents/{doc_id}/versions", status_code=201)
def create_version(doc_id: str) -> VersionOut:
    def insert(session: Session) -> VersionOut:
        doc = get_document_or_404(session, doc_id)
        latest = session.scalar(
            select(func.max(DocumentVersion.version_number)).where(
                DocumentVersion.document_id == doc_id
            )
        )
        now = datetime.now(UTC)
        version = DocumentVersion(
            document_id=doc_id,
            version_number=(latest or 0) + 1,
            status="uploaded",
            created_at=now,
        )
        doc.updated_at = now
        session.add(version)
        session.flush()
        return VersionOut.model_validate(version)

    return write_with_retry(insert)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str) -> Response:
    def remove(session: Session) -> None:
        session.delete(get_document_or_404(session, doc_id))

    remove_documents([doc_id], lambda: write_with_retry(remove))
    return Response(status_code=204)
