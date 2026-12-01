import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from starlette.exceptions import HTTPException

from app.api.knowledge_bases import get_kb_or_404
from app.config import get_settings
from app.db import get_session, like_contains, session_scope, write_with_retry
from app.errors import ApiError
from app.ingestion.pipeline import create_run, dispatch_new
from app.models import Document, DocumentVersion
from app.pipeline_config import latest_default_version
from app.storage import (
    place,
    remove_documents,
    remove_tree,
    safe_path,
    sanitize_filename,
    save_stream,
    temp_part,
)
from app.validation import FORMATS, resolve_format, validate
from app.vector_store import queue_document_cleanup
from examples import download_transformer_paper as sample

log = logging.getLogger(__name__)

FRAMING_BYTES = 1024 * 1024  # multipart boundaries and headers around the file


class CappedRequest(Request):
    """A request whose body is cut off at the upload cap while it streams in.

    FastAPI's `max_body_size` would do this too, but its Content-Length refusal is a fixed
    plain-text 413 that cannot carry the error envelope with `details.max`.
    """

    async def stream(self) -> AsyncIterator[bytes]:
        cap = get_settings().max_upload_bytes + FRAMING_BYTES
        if int(self.headers.get("content-length") or 0) > cap:
            raise HTTPException(413)
        total = 0
        async for chunk in super().stream():
            total += len(chunk)
            if total > cap:
                raise HTTPException(413)
            yield chunk


class CappedRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def capped(request: Request) -> Response:
            return await handler(CappedRequest(request.scope, request.receive))

        return capped


router = APIRouter(tags=["documents"], route_class=CappedRoute)

Status = Literal["uploaded", "processing", "ready", "failed"]
# Document ids are always UUIDs; anything else is refused before it can reach storage.
DocId = Annotated[
    str,
    StringConstraints(
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    ),
]


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_number: int
    status: Status


class RunRef(BaseModel):
    id: str
    status: str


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
    latest_run: RunRef | None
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
            "latest_run": doc.latest_run_id
            and {"id": doc.latest_run_id, "status": doc.latest_run_status},
        }


class DocumentDetail(DocumentOut):
    versions: list[VersionOut]


class DocumentCreated(BaseModel):
    document: DocumentOut
    version: VersionOut
    run_id: str | None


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
    start_run: bool = True,
) -> DocumentCreated:
    """Move a validated temp file into place and record it with version 1 and, unless
    `start_run` is false, its first run.

    On any failure no document directory is left behind.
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
    committed = False

    def insert(session: Session) -> DocumentCreated:
        session.add(doc)
        session.flush()
        run = None
        if start_run:
            run, _ = create_run(
                session,
                document_version_id=doc.versions[0].id,
                config_version_id=latest_default_version(session).id,
                idempotency_key=f"upload:{doc.versions[0].id}",
            )
        return DocumentCreated(
            document=DocumentOut.model_validate(doc),
            version=VersionOut.model_validate(doc.versions[0]),
            run_id=run.id if run else None,
        )

    try:
        place(tmp_path, doc.file_path)
        result = write_with_retry(insert)
        committed = True
        if result.run_id:
            dispatch_new(result.run_id)
        return result
    except IntegrityError as exc:
        # SQLite names the violated columns, not the constraint.
        reason = str(exc.orig)
        if "FOREIGN KEY" in reason:
            raise ApiError(
                "knowledge_base_not_found", "Knowledge base not found", 404
            ) from exc
        if "documents.checksum" not in reason:
            raise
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
        if not committed:
            remove_tree(safe_path(doc.file_path).parent)


@router.post("/knowledge-bases/{kb_id}/documents", status_code=202)
def upload_document(
    kb_id: str, file: UploadFile, start_run: bool = True
) -> DocumentCreated:
    with session_scope() as session:
        get_kb_or_404(session, kb_id)
    raw_name = file.filename or ""
    fmt = resolve_format(file.content_type, raw_name)
    with temp_part() as part:
        checksum, size = save_stream(file, part, get_settings().max_upload_bytes)
        page_count = validate(part, fmt)
        return add_document(
            kb_id,
            part,
            fmt,
            sanitize_filename(raw_name, fmt),
            checksum,
            size,
            page_count,
            None,
            start_run,
        )


@router.post("/knowledge-bases/{kb_id}/sample-document", status_code=202)
async def add_sample_document(kb_id: str) -> DocumentCreated:
    with session_scope() as session:
        get_kb_or_404(session, kb_id)
    with temp_part() as part:
        code = await asyncio.to_thread(sample.main, ["--out", str(part)])
        if code:
            failures = {
                1: (
                    "sample_checksum_mismatch",
                    "The downloaded paper failed verification",
                ),
                2: ("sample_download_failed", "The paper could not be downloaded"),
            }
            raise ApiError(*failures[code], 502)
        page_count = await asyncio.to_thread(validate, part, "pdf")
        return await asyncio.to_thread(
            add_document,
            kb_id,
            part,
            "pdf",
            "attention-is-all-you-need.pdf",
            sample.sha256_of(part),
            part.stat().st_size,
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
    doc_id: DocId, session: Annotated[Session, Depends(get_session)]
) -> DocumentDetail:
    return DocumentDetail.model_validate(get_document_or_404(session, doc_id))


@router.get("/documents/{doc_id}/file")
def read_document_file(doc_id: DocId) -> FileResponse:
    # Read the row in a short session: it must not stay open while the file streams.
    with session_scope() as session:
        doc = get_document_or_404(session, doc_id)
    path = safe_path(doc.file_path)
    if not path.is_file():
        log.error("original file missing for document %s", doc.id)
        raise ApiError("document_file_missing", "The original file is missing", 404)
    served = FORMATS[doc.format]
    headers = {"X-Content-Type-Options": "nosniff"}
    if doc.format == "html":
        headers["Content-Security-Policy"] = "sandbox"
    return FileResponse(
        path,
        media_type=served.media_type,
        filename=doc.filename,
        content_disposition_type=served.disposition,
        headers=headers,
    )


@router.post("/documents/{doc_id}/versions", status_code=201)
def create_version(doc_id: DocId) -> VersionOut:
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
def delete_document(doc_id: DocId) -> Response:
    with session_scope() as session:
        doc = get_document_or_404(session, doc_id)
        kb_id, file_path = doc.knowledge_base_id, doc.file_path

    def remove(session: Session) -> None:
        queue_document_cleanup(session, doc_id)
        session.delete(get_document_or_404(session, doc_id))

    remove_documents(kb_id, [file_path], lambda: write_with_retry(remove))
    return Response(status_code=204)
