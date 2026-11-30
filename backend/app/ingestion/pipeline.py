"""Run orchestration: plan, events, status transitions, launch, outbox dispatch, claim.

SQLite is the only authority; Redis carries run ids. Every state change and its event
commit in one write transaction, and no transaction is open during a broker call.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime

from kombu.exceptions import OperationalError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.models import (
    Document,
    DocumentVersion,
    Outbox,
    PipelineEvent,
    PipelineRun,
    StageExecution,
)
from app.snapshots import create_snapshot
from app.worker import celery_app

logger = logging.getLogger(__name__)

PIPELINE_ORDER = (
    "upload",
    "partition",
    "chunk",
    "classify",
    "summarize",
    "prepare_documents",
    "embed",
    "index",
    "validate",
)
# T08..T11 register their stage functions here.
STAGES: dict[str, Callable] = {}

TERMINAL = ("completed", "failed", "cancelled")
# What a run's status means for its document and version rows.
DOCUMENT_STATUS = {
    "running": "processing",
    "completed": "ready",
    "failed": "failed",
    "cancelled": "uploaded",
}


def plan() -> list[str]:
    """The stages one run executes: `upload` plus every registered stage, in order."""
    return [s for s in PIPELINE_ORDER if s == "upload" or s in STAGES]


def append_event(session: Session, run_id: str, event_type: str, payload: dict) -> int:
    """Add the run's next event; the caller's BEGIN IMMEDIATE keeps sequences gap-free."""
    sequence = (
        session.scalar(
            select(func.max(PipelineEvent.sequence)).where(
                PipelineEvent.run_id == run_id
            )
        )
        or 0
    ) + 1
    session.add(
        PipelineEvent(
            run_id=run_id,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            created_at=datetime.now(UTC),
        )
    )
    session.flush()
    return sequence


def transition(
    session: Session,
    run_id: str,
    from_statuses: tuple[str, ...],
    to: str,
    *,
    reason: str = "user",
    **fields,
) -> bool:
    """The one writer of a run's status: conditional update, document status, event."""
    now = datetime.now(UTC)
    if to in TERMINAL:
        fields.setdefault("finished_at", now)
    row = session.execute(
        update(PipelineRun)
        .where(PipelineRun.id == run_id, PipelineRun.status.in_(from_statuses))
        .values(status=to, **fields)
        .returning(PipelineRun.document_version_id, PipelineRun.attempt)
    ).first()
    if row is None:
        return False
    if status := DOCUMENT_STATUS.get(to):
        document_id = session.scalar(
            update(DocumentVersion)
            .where(DocumentVersion.id == row.document_version_id)
            .values(status=status)
            .returning(DocumentVersion.document_id)
        )
        session.execute(
            update(Document)
            .where(Document.id == document_id)
            .values(status=status, updated_at=now)
        )
    if to == "retrying":
        append_event(
            session, run_id, "run.retrying", {"attempt": row.attempt, "reason": reason}
        )
    elif to in TERMINAL:
        append_event(session, run_id, f"run.{to}", {"error": fields.get("error")})
    return True


def create_run(
    session: Session,
    *,
    document_version_id: str,
    config_version_id: str,
    idempotency_key: str,
    prompt_version_ids: dict[str, str] | None = None,
    diagnostic: str | None = None,
) -> tuple[PipelineRun, bool]:
    """Freeze the snapshot and insert the run, its stage rows, event and outbox row.

    Runs inside the caller's write transaction and never commits.
    """
    snapshot = create_snapshot(
        session,
        kind="ingestion",
        config_version_id=config_version_id,
        prompt_version_ids=prompt_version_ids,
        document_version_id=document_version_id,
        diagnostic=diagnostic,
    )
    existing = session.scalar(
        select(PipelineRun).where(PipelineRun.idempotency_key == idempotency_key)
    )
    if existing:
        if existing.snapshot_id != snapshot.id:
            raise ApiError(
                "idempotency_key_conflict",
                "This Idempotency-Key was used with different inputs.",
                409,
            )
        return existing, False
    active = session.scalar(
        select(PipelineRun.id).where(
            PipelineRun.document_version_id == document_version_id,
            PipelineRun.snapshot_id == snapshot.id,
            PipelineRun.status.not_in(TERMINAL),
        )
    )
    if active:
        raise ApiError(
            "run_in_progress",
            "This document version is already running with this configuration.",
            409,
            {"run_id": active},
        )
    now = datetime.now(UTC)
    run = PipelineRun(
        document_version_id=document_version_id,
        snapshot_id=snapshot.id,
        status="pending",
        idempotency_key=idempotency_key,
        attempt=1,
        created_at=now,
    )
    session.add(run)
    session.flush()
    stages = plan()
    session.add_all(
        StageExecution(
            run_id=run.id,
            stage=stage,
            attempt=1,
            status="completed" if stage == "upload" else "pending",
            started_at=now if stage == "upload" else None,
            finished_at=now if stage == "upload" else None,
            duration_ms=0 if stage == "upload" else None,
        )
        for stage in stages
    )
    session.add(Outbox(run_id=run.id, status="pending", attempts=0, created_at=now))
    append_event(session, run.id, "run.created", {"run_id": run.id, "stages": stages})
    return run, True


def dispatch(outbox_id: str) -> bool:
    """Publish the run id to the broker, outside any transaction.

    With the broker down the row stays pending and the reconciler retries; the caller's
    202 stays valid.
    """
    with session_scope() as session:
        run_id = session.scalar(select(Outbox.run_id).where(Outbox.id == outbox_id))
    task_id = f"{run_id}:{outbox_id}"
    try:
        celery_app.send_task("app.run_pipeline", args=[run_id], task_id=task_id)
    except OperationalError:
        logger.warning("dispatch failed, outbox stays pending run_id=%s", run_id)
        write_with_retry(
            lambda s: s.execute(
                update(Outbox)
                .where(Outbox.id == outbox_id)
                .values(attempts=Outbox.attempts + 1)
            )
        )
        return False

    def mark_sent(session: Session) -> None:
        session.execute(
            update(Outbox)
            .where(Outbox.id == outbox_id, Outbox.status == "pending")
            .values(
                status="sent", sent_at=datetime.now(UTC), attempts=Outbox.attempts + 1
            )
        )
        session.execute(
            update(PipelineRun)
            .where(PipelineRun.id == run_id)
            .values(celery_task_id=task_id)
        )

    write_with_retry(mark_sent)
    return True


def launch_run(**inputs) -> tuple[PipelineRun, bool]:
    """Create the run (committed), then enqueue it; same arguments as `create_run`."""
    run, created = write_with_retry(lambda s: create_run(s, **inputs))
    if created:
        with session_scope() as session:
            outbox_id = session.scalar(select(Outbox.id).where(Outbox.run_id == run.id))
        dispatch(outbox_id)
    return run, created


def claim_run(run_id: str) -> bool:
    """Take a pending or retrying run; false means another delivery owns it or it is done."""
    now = datetime.now(UTC)
    return write_with_retry(
        lambda s: transition(
            s,
            run_id,
            ("pending", "retrying"),
            "running",
            started_at=func.coalesce(PipelineRun.started_at, now),
            heartbeat_at=now,
        )
    )
