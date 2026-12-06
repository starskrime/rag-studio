from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.api.documents import DocId, get_document_or_404
from app.api.knowledge_bases import get_kb_or_404
from app.api.sse import tail_events
from app.config import get_settings
from app.db import get_session, session_scope
from app.errors import ApiError
from app.ingestion import pipeline
from app.ingestion.pipeline import PIPELINE_ORDER, TERMINAL, get_run, launch_run
from app.models import (
    Document,
    DocumentVersion,
    PipelineEvent,
    PipelineRun,
    RunSnapshot,
    StageExecution,
)
from app.pipeline_config import not_found
from app.snapshots import SetupOverrides

router = APIRouter(tags=["pipeline runs"])

EVENT_BATCH = 200


class IngestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_version_id: str | None = None
    config_version_id: str
    prompt_version_ids: dict[str, str] | None = None
    overrides: SetupOverrides | None = None


class RunAccepted(BaseModel):
    run_id: str
    status: str
    snapshot_id: str


class RunOut(BaseModel):
    id: str
    document_id: str
    document_version_id: str
    filename: str
    version_number: int
    snapshot_id: str
    snapshot_hash: str
    status: str
    attempt: int
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    heartbeat_at: datetime | None
    error: dict | None


class StageOut(BaseModel):
    id: str
    stage: str
    attempt: int
    status: str
    counts: dict | None
    artifact_refs: list[dict] | None
    checkpoint: dict | None
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    error: dict | None


class RunPage(BaseModel):
    items: list[RunOut]
    total: int
    limit: int
    offset: int


# A run with the rows `RunOut` needs, joined through version, document and snapshot.
RUN_ROWS = (
    select(
        PipelineRun,
        Document.id,
        Document.filename,
        DocumentVersion.version_number,
        RunSnapshot.hash,
    )
    .join(DocumentVersion, DocumentVersion.id == PipelineRun.document_version_id)
    .join(Document, Document.id == DocumentVersion.document_id)
    .join(RunSnapshot, RunSnapshot.id == PipelineRun.snapshot_id)
)


def run_out(row) -> RunOut:
    run, document_id, filename, version_number, snapshot_hash = row
    return RunOut(
        **{f: getattr(run, f) for f in RunOut.model_fields if hasattr(run, f)},
        document_id=document_id,
        filename=filename,
        version_number=version_number,
        snapshot_hash=snapshot_hash,
    )


def read_run(session: Session, run_id: str) -> RunOut:
    row = session.execute(RUN_ROWS.where(PipelineRun.id == run_id)).first()
    if row is None:
        raise ApiError("run_not_found", "No such run.", 404)
    return run_out(row)


@router.post("/documents/{doc_id}/ingest", status_code=202)
def ingest(
    doc_id: DocId,
    body: IngestIn,
    response: Response,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=128)],
) -> RunAccepted:
    with session_scope() as session:
        get_document_or_404(session, doc_id)
        version_id = session.scalar(
            select(DocumentVersion.id)
            .where(
                DocumentVersion.document_id == doc_id,
                DocumentVersion.id == (body.document_version_id or DocumentVersion.id),
            )
            .order_by(DocumentVersion.version_number.desc())
        )
    if version_id is None:
        raise not_found("The document version")
    run, created = launch_run(
        document_version_id=version_id,
        config_version_id=body.config_version_id,
        prompt_version_ids=body.prompt_version_ids,
        overrides=body.overrides and body.overrides.model_dump(exclude_none=True),
        idempotency_key=idempotency_key,
    )
    if not created:
        response.status_code = 200
    return RunAccepted(run_id=run.id, status=run.status, snapshot_id=run.snapshot_id)


@router.get("/pipeline-runs/{run_id}")
def read_run_route(
    run_id: str, session: Annotated[Session, Depends(get_session)]
) -> RunOut:
    return read_run(session, run_id)


@router.get("/pipeline-runs/{run_id}/stages")
def list_stages(
    run_id: str, session: Annotated[Session, Depends(get_session)]
) -> list[StageOut]:
    get_run(session, run_id)
    rows = session.scalars(
        select(StageExecution).where(StageExecution.run_id == run_id)
    ).all()
    rows.sort(key=lambda r: (PIPELINE_ORDER.index(r.stage), r.attempt))
    return [StageOut.model_validate(r, from_attributes=True) for r in rows]


def read_status(run_id: str) -> str:
    with session_scope() as session:
        return get_run(session, run_id).status


def read_events(run_id: str, after: int) -> list[PipelineEvent]:
    with session_scope() as session:
        return list(
            session.scalars(
                select(PipelineEvent)
                .where(PipelineEvent.run_id == run_id, PipelineEvent.sequence > after)
                .order_by(PipelineEvent.sequence)
                .limit(EVENT_BATCH)
            )
        )


def existing_run(run_id: str) -> str:
    """Refuse an unknown run before the stream starts: headers are sent with the first event."""
    read_status(run_id)
    return run_id


@router.get("/pipeline-runs/{run_id}/events", response_class=EventSourceResponse)
async def stream_events(
    run_id: Annotated[str, Depends(existing_run)],
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> AsyncIterator[ServerSentEvent]:
    # FastAPI streams only generator endpoints, so the shared tail is re-yielded.
    async for event in tail_events(
        lambda: read_status(run_id),
        lambda after: read_events(run_id, after),
        TERMINAL,
        last_event_id or 0,
        get_settings().pipeline_sse_poll_s,
    ):
        yield event


@router.post("/pipeline-runs/{run_id}/retry", status_code=202)
def retry(run_id: str, session: Annotated[Session, Depends(get_session)]) -> RunOut:
    pipeline.retry_run(run_id)
    return read_run(session, run_id)


@router.post("/pipeline-runs/{run_id}/cancel", status_code=202)
def cancel(run_id: str, session: Annotated[Session, Depends(get_session)]) -> RunOut:
    pipeline.cancel_run(run_id)
    return read_run(session, run_id)


@router.get("/documents/{doc_id}/runs")
def list_runs(
    doc_id: DocId,
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RunPage:
    get_document_or_404(session, doc_id)
    return run_page(session, RUN_ROWS.where(Document.id == doc_id), limit, offset)


@router.get("/knowledge-bases/{kb_id}/runs")
def list_kb_runs(
    kb_id: str,
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RunPage:
    get_kb_or_404(session, kb_id)
    query = RUN_ROWS.where(Document.knowledge_base_id == kb_id)
    return run_page(session, query, limit, offset)


def run_page(session: Session, query: Select, limit: int, offset: int) -> RunPage:
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(
        query.order_by(PipelineRun.created_at.desc(), PipelineRun.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return RunPage(
        items=[run_out(r) for r in rows], total=total or 0, limit=limit, offset=offset
    )
