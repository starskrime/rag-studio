"""Run orchestration: plan, events, status transitions, launch, outbox dispatch, claim.

SQLite is the only authority; Redis carries run ids. Every state change and its event
commit in one write transaction, and no transaction is open during a broker call.
"""

import logging
import random
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from kombu.exceptions import OperationalError
from pydantic import BaseModel, ConfigDict
from sqlalchemy import ColumnElement, exists, func, select, true, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import DatabaseBusy, session_scope, write_with_retry
from app.errors import ApiError
from app.models import (
    Document,
    DocumentVersion,
    Outbox,
    PipelineEvent,
    PipelineRun,
    RunSnapshot,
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
# Stage modules register with setdefault, so a test stage (fake_stages) wins whatever the import order.
STAGES: dict[str, Callable[["StageContext"], "StageResult"]] = {}

TERMINAL = ("completed", "failed", "cancelled")
# What a run's status means for its document and version rows.
DOCUMENT_STATUS = {
    "running": "processing",
    "completed": "ready",
    "failed": "failed",
    "cancelled": "uploaded",
}


class TransientStageError(Exception):
    """Raised by a stage for a failure worth retrying; every other exception is final."""


class StageError(Exception):
    """A final failure a stage raises on purpose; its text (cause and fix) is shown to the user."""


class StageContext(BaseModel):
    """What a stage may see: its snapshot, checkpoint and run-scoped helpers, nothing mutable."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    run_id: str
    document_version_id: str
    attempt: int
    snapshot: dict
    checkpoint: dict | None
    artifact_dir: Path
    emit: Callable[[str, dict], None]
    # Raises InterruptedError when the run was cancelled.
    check_cancelled: Callable[[], None]
    save_checkpoint: Callable[[dict], None]
    # Runs fn(session) in one write transaction; a no-op once a newer attempt owns the run.
    write: Callable[[Callable[[Session], Any]], Any]


class StageResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    counts: dict
    artifact_refs: list[dict]
    checkpoint: dict | None = None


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
    owner_attempt: int | None = None,
    **fields,
) -> bool:
    """The one writer of a run's status: conditional update, document status, event.

    `owner_attempt` makes it a no-op once a newer attempt has taken the run over.
    """
    now = datetime.now(UTC)
    if to in TERMINAL:
        fields.setdefault("finished_at", now)
    row = session.execute(
        update(PipelineRun)
        .where(
            PipelineRun.id == run_id,
            PipelineRun.status.in_(from_statuses),
            PipelineRun.attempt == func.coalesce(owner_attempt, PipelineRun.attempt),
        )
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
    overrides: dict | None = None,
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
        overrides=overrides,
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


def dispatch_new(run_id: str) -> bool:
    """Enqueue a just-committed run through its single outbox row."""
    with session_scope() as session:
        outbox_id = session.scalar(select(Outbox.id).where(Outbox.run_id == run_id))
    return dispatch(outbox_id)


def launch_run(**inputs) -> tuple[PipelineRun, bool]:
    """Create the run (committed), then enqueue it; same arguments as `create_run`."""
    run, created = write_with_retry(lambda s: create_run(s, **inputs))
    if created:
        dispatch_new(run.id)
    return run, created


def claim_run(run_id: str) -> int | None:
    """Take a pending or retrying run and return its attempt; None means another delivery owns it or it is done."""
    now = datetime.now(UTC)

    def claim(session: Session) -> int | None:
        claimed = transition(
            session,
            run_id,
            ("pending", "retrying"),
            "running",
            started_at=func.coalesce(PipelineRun.started_at, now),
            heartbeat_at=now,
        )
        return (
            session.scalar(select(PipelineRun.attempt).where(PipelineRun.id == run_id))
            if claimed
            else None
        )

    return write_with_retry(claim)


def reconcile() -> dict[str, int]:
    """One recovery pass, safe to run concurrently: outbox rows and stale running runs."""
    settings = get_settings()
    now = datetime.now(UTC)
    with session_scope() as session:
        pending = session.scalars(
            select(Outbox.id).where(
                Outbox.status == "pending",
                Outbox.created_at
                < now - timedelta(seconds=settings.pipeline_outbox_grace_s),
            )
        ).all()
    counts = {"enqueued": sum(dispatch(outbox_id) for outbox_id in pending)}

    def recover(session: Session) -> tuple[int, list[str]]:
        # The write lock is held, so a heartbeat that landed first is seen here.
        stale = session.scalars(
            select(PipelineRun).where(
                PipelineRun.status == "running",
                PipelineRun.heartbeat_at
                < now - timedelta(seconds=settings.pipeline_stale_run_s),
            )
        ).all()
        failed, outbox_ids = 0, []
        for run in stale:
            lost = _error("worker_lost", "The worker stopped before the run finished.")
            if run.cancel_requested:
                to, row_status, fields = "cancelled", "cancelled", {}
            elif run.attempt >= settings.pipeline_run_max_attempts:
                to, row_status, fields = "failed", "failed", {"error": lost}
                failed += 1
            else:
                to, row_status = "retrying", "failed"
                fields = {"attempt": PipelineRun.attempt + 1}
            for row in session.scalars(
                select(StageExecution).where(
                    StageExecution.run_id == run.id, StageExecution.status == "running"
                )
            ):
                _apply_stage(
                    session,
                    row,
                    status=row_status,
                    error=None if to == "cancelled" else lost,
                    finished_at=now,
                )
            transition(
                session, run.id, ("running",), to, reason="worker_lost", **fields
            )
            if to == "retrying":
                outbox = Outbox(
                    run_id=run.id, status="pending", attempts=0, created_at=now
                )
                session.add(outbox)
                session.flush()
                outbox_ids.append(outbox.id)
        return failed, outbox_ids

    counts["failed"], outbox_ids = write_with_retry(recover)
    counts["requeued"] = len(outbox_ids)
    for outbox_id in outbox_ids:
        dispatch(outbox_id)
    return counts


def backoff_delay(n: int, base: float, cap: float) -> float:
    """Exponential delay with equal jitter: in [d/2, d], d capped."""
    d = min(cap, base * 2 ** (n - 1))
    return d / 2 + random.uniform(0, d / 2)


def get_run(session: Session, run_id: str) -> PipelineRun:
    run = session.get(PipelineRun, run_id)
    if run is None:
        raise ApiError("run_not_found", "No such run.", 404)
    return run


def _owned(run_id: str, attempt: int | None) -> ColumnElement[bool]:
    """True while `attempt` still owns the run; no attempt means the reconciler, which owns all."""
    return (
        true()
        if attempt is None
        else exists().where(PipelineRun.id == run_id, PipelineRun.attempt == attempt)
    )


def _apply_stage(
    session: Session, row: StageExecution, attempt: int | None = None, **fields
) -> None:
    """Update a stage row and announce it in the caller's transaction (no-op once superseded)."""
    updated = session.execute(
        update(StageExecution)
        .where(StageExecution.id == row.id, _owned(row.run_id, attempt))
        .values(**fields)
    )
    if not updated.rowcount:
        return
    append_event(
        session,
        row.run_id,
        "stage.updated",
        {
            "stage": row.stage,
            "attempt": row.attempt,
            "status": fields["status"],
            "counts": fields.get("counts"),
        },
    )


def _set_stage(row: StageExecution, attempt: int, **fields) -> None:
    write_with_retry(lambda s: _apply_stage(s, row, attempt, **fields))


def _next_row(run_id: str, stage: str, attempt: int) -> StageExecution:
    """The one row-selection rule: a pending row is used, otherwise attempt + 1."""

    def select_row(session: Session) -> StageExecution:
        if not session.scalar(select(_owned(run_id, attempt))):
            raise InterruptedError
        latest = session.scalars(
            select(StageExecution)
            .where(StageExecution.run_id == run_id, StageExecution.stage == stage)
            .order_by(StageExecution.attempt.desc())
        ).first()
        if latest.status == "pending":
            return latest
        row = StageExecution(
            run_id=run_id,
            stage=stage,
            attempt=latest.attempt + 1,
            status="pending",
            checkpoint=latest.checkpoint,
        )
        session.add(row)
        session.flush()
        return row

    return write_with_retry(select_row)


def _error(code: str, message: str) -> dict:
    return {"code": code, "message": message, "correlation_id": str(uuid.uuid4())}


def run_stage(
    run_id: str,
    stage: str,
    document_version_id: str,
    snapshot: dict,
    attempt: int,
    check_cancelled: Callable[[], None],
) -> dict | None:
    """Run one stage with bounded retries; returns the error dict when it failed."""
    settings = get_settings()
    row = _next_row(run_id, stage, attempt)

    def write(fn: Callable[[Session], Any]) -> Any:
        return write_with_retry(
            lambda s: s.scalar(select(_owned(run_id, attempt))) and fn(s)
        )

    for n in range(1, settings.pipeline_stage_max_attempts + 1):
        try:
            if n > 1:
                time.sleep(
                    backoff_delay(
                        n - 1,
                        settings.pipeline_backoff_base_s,
                        settings.pipeline_backoff_cap_s,
                    )
                )
                check_cancelled()
                row = _next_row(run_id, stage, attempt)
            started = time.monotonic()
            _set_stage(row, attempt, status="running", started_at=datetime.now(UTC))
            ctx = StageContext(
                run_id=run_id,
                document_version_id=document_version_id,
                attempt=row.attempt,
                snapshot=snapshot,
                checkpoint=row.checkpoint,
                artifact_dir=Path(settings.storage_root) / "runs" / run_id / stage,
                emit=lambda event_type, payload: write(
                    lambda s: append_event(s, run_id, event_type, payload)
                ),
                check_cancelled=check_cancelled,
                save_checkpoint=lambda data, row_id=row.id: write(
                    lambda s: s.execute(
                        update(StageExecution)
                        .where(StageExecution.id == row_id)
                        .values(checkpoint=data)
                    )
                ),
                write=write,
            )
            result = STAGES[stage](ctx)
        except InterruptedError:
            _set_stage(row, attempt, status="cancelled", finished_at=datetime.now(UTC))
            raise
        except Exception as exc:
            transient = isinstance(exc, TransientStageError)
            if transient and n < settings.pipeline_stage_max_attempts:
                error = _error("stage_transient", f"{stage} failed, retrying")
                status = "retrying"
            else:
                error = _error(
                    "retries_exhausted" if transient else "stage_failed",
                    str(exc)
                    if isinstance(exc, StageError | TransientStageError)
                    else f"{type(exc).__name__} in stage {stage}",
                )
                status = "failed"
            logger.exception(
                "stage failed run_id=%s stage=%s attempt=%s correlation_id=%s",
                run_id,
                stage,
                row.attempt,
                error["correlation_id"],
            )
            _set_stage(
                row, attempt, status=status, error=error, finished_at=datetime.now(UTC)
            )
            if status == "failed":
                return error
            continue
        _set_stage(
            row,
            attempt,
            status="completed",
            counts=result.counts,
            artifact_refs=result.artifact_refs,
            checkpoint=result.checkpoint,
            finished_at=datetime.now(UTC),
            duration_ms=round((time.monotonic() - started) * 1000),
        )
        return None


def run_stages(run_id: str, attempt: int, lost: threading.Event) -> None:
    """Run every unfinished stage of a claimed run, then finalize it.

    `lost` is set when the heartbeat finds a newer attempt owns the run: the loop then
    stops at its next check and every write it still makes is a no-op.
    """

    def check_cancelled() -> None:
        if lost.is_set():
            raise InterruptedError
        with session_scope() as session:
            if session.scalar(
                select(PipelineRun.cancel_requested | ~_owned(run_id, attempt)).where(
                    PipelineRun.id == run_id
                )
            ):
                raise InterruptedError

    with session_scope() as session:
        run = get_run(session, run_id)
        version_id = run.document_version_id
        snapshot = session.get(RunSnapshot, run.snapshot_id).canonical
        done = {
            r.stage
            for r in session.scalars(
                select(StageExecution).where(
                    StageExecution.run_id == run_id,
                    StageExecution.status == "completed",
                )
            )
        }
        planned = set(
            session.scalars(
                select(StageExecution.stage).where(StageExecution.run_id == run_id)
            )
        )
    try:
        for stage in PIPELINE_ORDER:
            if stage not in planned or stage in done:
                continue
            check_cancelled()
            if error := run_stage(
                run_id, stage, version_id, snapshot, attempt, check_cancelled
            ):
                write_with_retry(
                    lambda s: transition(
                        s,
                        run_id,
                        ("running",),
                        "failed",
                        owner_attempt=attempt,
                        error=error,
                    )
                )
                return
    except InterruptedError:
        write_with_retry(
            lambda s: transition(
                s, run_id, ("running",), "cancelled", owner_attempt=attempt
            )
        )
        return
    write_with_retry(
        lambda s: transition(
            s, run_id, ("running",), "completed", owner_attempt=attempt
        )
    )


def run_pipeline_task(run_id: str) -> None:
    """The Celery task body: claim, keep a heartbeat, run the stages."""
    if (attempt := claim_run(run_id)) is None:
        return
    stop, lost = threading.Event(), threading.Event()

    def beat() -> None:
        while not stop.wait(get_settings().pipeline_heartbeat_interval_s):
            try:
                owned = write_with_retry(
                    lambda s: (
                        s.execute(
                            update(PipelineRun)
                            .where(
                                PipelineRun.id == run_id,
                                PipelineRun.status == "running",
                                PipelineRun.attempt == attempt,
                            )
                            .values(heartbeat_at=datetime.now(UTC))
                        ).rowcount
                    )
                )
            except DatabaseBusy:
                logger.warning("heartbeat skipped, database busy run_id=%s", run_id)
                continue
            if not owned:
                lost.set()
                return

    heartbeat = threading.Thread(target=beat, daemon=True)
    heartbeat.start()
    try:
        run_stages(run_id, attempt, lost)
    finally:
        stop.set()
        heartbeat.join()


def cancel_run(run_id: str) -> PipelineRun:
    """Cancel a pending or retrying run now; flag a running one for its next check."""

    def cancel(session: Session) -> PipelineRun:
        run = get_run(session, run_id)
        if run.status in TERMINAL:
            raise ApiError("run_terminal", "The run already finished.", 409)
        if run.status == "running":
            run.cancel_requested = True
        else:
            transition(session, run_id, ("pending", "retrying"), "cancelled")
        session.flush()
        session.refresh(run)
        return run

    return write_with_retry(cancel)


def retry_run(run_id: str) -> PipelineRun:
    """Re-queue a failed or cancelled run: same run, same snapshot, a new attempt."""

    def retry(session: Session) -> tuple[PipelineRun, str]:
        run = get_run(session, run_id)
        if not transition(
            session,
            run_id,
            ("failed", "cancelled"),
            "retrying",
            attempt=PipelineRun.attempt + 1,
            cancel_requested=False,
            error=None,
            finished_at=None,
        ):
            raise ApiError(
                "run_not_retryable", "Only a failed or cancelled run can retry.", 409
            )
        outbox = Outbox(
            run_id=run_id, status="pending", attempts=0, created_at=datetime.now(UTC)
        )
        session.add(outbox)
        session.flush()
        session.refresh(run)
        return run, outbox.id

    run, outbox_id = write_with_retry(retry)
    dispatch(outbox_id)
    return run


import app.ingestion.chunk  # registers itself into STAGES
import app.ingestion.partition  # registers itself into STAGES
import app.ingestion.summarize  # registers itself into STAGES

import app.ingestion.index  # registers itself into STAGES  # isort: skip

if get_settings().rag_test_stages:
    import app.ingestion.fake_stages  # noqa: F401  (registers itself into STAGES)
