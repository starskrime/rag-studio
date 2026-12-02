"""launch_run on real migrations: idempotency, outbox state with a dead broker, atomic events."""

import threading
import time
import uuid

import pytest
from sqlalchemy import func, select

from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.events import append_event
from app.ingestion import pipeline
from app.models import (
    Document,
    DocumentVersion,
    Outbox,
    PipelineEvent,
    PipelineRun,
    RunSnapshot,
    StageExecution,
)


def _count(model) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


def test_same_key_returns_the_same_run_without_new_rows(env, sent):
    """AC1: a repeated Idempotency-Key makes one run, snapshot, outbox row and run.created event."""
    first = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k"
    )
    again = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k"
    )
    assert (first[1], again[1]) == (True, False)
    assert first[0].id == again[0].id
    assert [_count(m) for m in (PipelineRun, RunSnapshot, Outbox)] == [1, 1, 1]
    with session_scope() as s:
        events = s.execute(
            select(PipelineEvent.sequence, PipelineEvent.event_type)
        ).all()
        outbox = s.scalar(select(Outbox))
        task_id = s.scalar(select(PipelineRun.celery_task_id))
    assert events == [(1, "run.created")]
    assert outbox.status == "sent" and outbox.attempts == 1
    assert task_id == f"{first[0].id}:{outbox.id}"
    assert len(sent) == 1 and sent[0][1]["args"] == [first[0].id]


def test_key_reused_with_other_inputs_is_a_conflict(env, sent, other_config):
    """The same key with a different config version is a 409, never a silent other run."""
    pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k"
    )
    other = other_config(env)
    with pytest.raises(ApiError) as exc:
        pipeline.launch_run(
            document_version_id="v0", config_version_id=other, idempotency_key="k"
        )
    assert (exc.value.status_code, exc.value.code) == (409, "idempotency_key_conflict")


def test_new_key_same_inputs_is_in_progress_but_other_config_is_allowed(
    env, sent, other_config
):
    """AC1b: same document and config under a new key is run_in_progress; another config starts a run."""
    run, _ = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k1"
    )
    with pytest.raises(ApiError) as exc:
        pipeline.launch_run(
            document_version_id="v0", config_version_id=env, idempotency_key="k2"
        )
    assert (exc.value.status_code, exc.value.code) == (409, "run_in_progress")
    assert exc.value.details == {"run_id": run.id}
    other = other_config(env)
    second, created = pipeline.launch_run(
        document_version_id="v0", config_version_id=other, idempotency_key="k3"
    )
    assert created and second.id != run.id


def test_planned_stage_rows_exist_from_launch(env, sent):
    """The upload stage is completed and every other planned stage pending at launch."""
    run, _ = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k"
    )
    with session_scope() as s:
        rows = s.execute(
            select(
                StageExecution.stage, StageExecution.status, StageExecution.attempt
            ).where(StageExecution.run_id == run.id)
        ).all()
    assert rows == [("upload", "completed", 1)]


def test_dead_broker_leaves_a_pending_outbox_row_within_the_bound(env, point_broker):
    """AC2 (state): with Redis unreachable launch_run returns fast, the outbox stays pending and the run pending."""
    point_broker("redis://127.0.0.1:1/0")
    started = time.monotonic()
    _, created = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k"
    )
    assert created and time.monotonic() - started < 8
    with session_scope() as s:
        outbox = s.scalar(select(Outbox))
        status = s.scalar(select(PipelineRun.status))
    assert (outbox.status, outbox.attempts, status) == ("pending", 1, "pending")


def test_events_and_run_commit_together(env):
    """A rollback after append_event leaves neither the run nor its events."""

    def boom(s):
        run, _ = pipeline.create_run(
            s, document_version_id="v0", config_version_id=env, idempotency_key="k"
        )
        append_event(s, PipelineEvent, "run_id", run.id, "stage.updated", {})
        raise RuntimeError("abort")

    with pytest.raises(RuntimeError):
        write_with_retry(boom)
    assert [_count(m) for m in (PipelineRun, PipelineEvent, RunSnapshot)] == [0, 0, 0]


def test_concurrent_creates_and_events_stay_unique_and_gap_free(env):
    """AC14 (threads): ten concurrent create_run calls and ten concurrent appends hit no lock error and no sequence gap."""
    errors, runs = [], []

    def launch(n: int) -> None:
        try:
            runs.append(
                write_with_retry(
                    lambda s: pipeline.create_run(
                        s,
                        document_version_id=f"v{n}",
                        config_version_id=env,
                        idempotency_key=f"k{n}",
                    )
                )[0].id
            )
        except Exception as exc:  # noqa: BLE001 - collected and asserted below
            errors.append(exc)

    def append() -> None:
        try:
            write_with_retry(
                lambda s: append_event(
                    s, PipelineEvent, "run_id", runs[0], "stage.updated", {}
                )
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    for target in (launch, append):
        threads = [
            threading.Thread(target=target, args=(n,) if target is launch else ())
            for n in range(10)
        ]
        [t.start() for t in threads]
        [t.join() for t in threads]
    assert errors == [] and len(runs) == 10
    with session_scope() as s:
        seqs = s.scalars(
            select(PipelineEvent.sequence)
            .where(PipelineEvent.run_id == runs[0])
            .order_by(PipelineEvent.sequence)
        ).all()
    assert seqs == list(range(1, 12))


def test_document_status_follows_the_claim_not_the_launch(env, sent):
    """Document and version stay uploaded after launch and become processing on claim."""
    run, _ = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k"
    )

    def statuses():
        with session_scope() as s:
            return s.get(Document, str(uuid.UUID(int=0))).status, s.get(
                DocumentVersion, "v0"
            ).status

    assert statuses() == ("uploaded", "uploaded")
    assert pipeline.claim_run(run.id)
    assert statuses() == ("processing", "processing")
