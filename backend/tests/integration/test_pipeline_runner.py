"""The stage runner against real migrations: snapshot-only inputs, retries, resume, cancel."""

import hashlib
import json
import threading
import time
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, update

from app.config import get_settings
from app.db import DatabaseBusy, session_scope, write_with_retry
from app.errors import ApiError
from app.ingestion import fake_stages, pipeline
from app.ingestion.pipeline import StageResult, TransientStageError
from app.models import (
    Document,
    PipelineEvent,
    PipelineRun,
    PromptVersion,
    RunSnapshot,
    StageExecution,
)
from app.prompts import get_default_version_id, save_version, set_default


@pytest.fixture
def delays(monkeypatch):
    """Record backoff arguments and wait for no time."""
    calls = []
    monkeypatch.setattr(
        pipeline, "backoff_delay", lambda n, base, cap: calls.append(n) or 0
    )
    return calls


def _stage(counts=None):
    return lambda ctx: StageResult(counts=counts or {"n": 1}, artifact_refs=[])


def _launch(env, stages: dict, key="k", version="v0") -> str:
    """Register stage functions, launch a run and return its id."""
    pipeline.STAGES.clear()
    pipeline.STAGES.update(stages)
    return pipeline.launch_run(
        document_version_id=version, config_version_id=env, idempotency_key=key
    )[0].id


def _rows(run_id) -> list[tuple[str, int, str]]:
    with session_scope() as s:
        return [
            tuple(r)
            for r in s.execute(
                select(
                    StageExecution.stage,
                    StageExecution.attempt,
                    StageExecution.status,
                )
                .where(StageExecution.run_id == run_id)
                .order_by(StageExecution.stage, StageExecution.attempt)
            )
        ]


def _run(run_id) -> PipelineRun:
    with session_scope() as s:
        return s.get(PipelineRun, run_id)


def _events(run_id) -> list[tuple[int, str]]:
    with session_scope() as s:
        return [
            tuple(r)
            for r in s.execute(
                select(PipelineEvent.sequence, PipelineEvent.event_type)
                .where(PipelineEvent.run_id == run_id)
                .order_by(PipelineEvent.sequence)
            )
        ]


def test_stages_read_only_the_snapshot_even_after_config_and_prompt_edits(
    env, sent, other_config
):
    """AC3: edits after launch change nothing a stage sees."""
    seen = []
    run_id = _launch(
        env,
        {
            "partition": lambda ctx: (
                seen.append(ctx.snapshot) or StageResult(counts={}, artifact_refs=[])
            )
        },
    )
    with session_scope() as s:
        stored = s.get(RunSnapshot, _run(run_id).snapshot_id).canonical
        prompt_version_id = get_default_version_id(s, "search_text")
        version = s.get(PromptVersion, prompt_version_id)
        prompt_id, template = version.prompt_id, version.template
    other_config(env)

    def edit(s):
        new = save_version(
            s, prompt_id, template={k: v + " edited" for k, v in template.items()},
            restore_from_version_id=None, parent_id=prompt_version_id, note=None,
            expected_latest_id=prompt_version_id,
        )  # fmt: skip
        set_default(s, "search_text", new.id)

    write_with_retry(edit)
    pipeline.run_pipeline_task(run_id)
    assert seen == [stored]
    assert _run(run_id).status == "completed"


def test_three_stages_leave_rows_events_and_counts(env, sent):
    """AC4: one row per stage with status, counts, duration and gap-free events."""
    names = ("partition", "chunk", "embed")
    run_id = _launch(env, {n: _stage({"n": i}) for i, n in enumerate(names)})
    pipeline.run_pipeline_task(run_id)
    assert _rows(run_id) == [
        ("chunk", 1, "completed"),
        ("embed", 1, "completed"),
        ("partition", 1, "completed"),
        ("upload", 1, "completed"),
    ]
    with session_scope() as s:
        rows = s.scalars(select(StageExecution).where(StageExecution.run_id == run_id))
        by_stage = {r.stage: r for r in rows}
    assert by_stage["embed"].counts == {"n": 2}
    assert by_stage["embed"].duration_ms is not None
    assert by_stage["embed"].finished_at is not None
    sequences = [seq for seq, _ in _events(run_id)]
    assert sequences == list(range(1, len(sequences) + 1))
    assert _events(run_id)[-1][1] == "run.completed"
    assert _run(run_id).status == "completed"


def test_transient_errors_retry_with_backoff_then_succeed(env, sent, delays):
    """AC5: transient twice then success is retrying, retrying, completed."""
    attempts = []

    def flaky(ctx):
        attempts.append(ctx.attempt)
        if ctx.attempt < 3:
            raise TransientStageError("later")
        return StageResult(counts={}, artifact_refs=[])

    run_id = _launch(env, {"partition": flaky})
    pipeline.run_pipeline_task(run_id)
    assert [r[1:] for r in _rows(run_id) if r[0] == "partition"] == [
        (1, "retrying"), (2, "retrying"), (3, "completed"),
    ]  # fmt: skip
    assert delays == [1, 2]
    assert _run(run_id).status == "completed"


def test_a_non_transient_error_fails_once_without_leaking_the_message(
    env, sent, delays
):
    """AC5: a ValueError is one failed row and a failed run with a safe error."""

    def broken(ctx):
        raise ValueError("secret-detail-sk-123")

    run_id = _launch(env, {"partition": broken})
    pipeline.run_pipeline_task(run_id)
    assert [r for r in _rows(run_id) if r[0] == "partition"] == [
        ("partition", 1, "failed")
    ]
    run = _run(run_id)
    assert run.status == "failed" and delays == []
    assert run.error["code"] == "stage_failed" and run.error["correlation_id"]
    assert "secret-detail" not in str(run.error)
    assert "Traceback" not in str(run.error)


def test_exhausted_retries_fail_the_run(env, sent, delays):
    """AC5: the third transient failure is retries_exhausted, after two waits."""

    def always(ctx):
        raise TransientStageError("x")

    run_id = _launch(env, {"partition": always})
    pipeline.run_pipeline_task(run_id)
    assert [r[2] for r in _rows(run_id) if r[0] == "partition"] == [
        "retrying", "retrying", "failed",
    ]  # fmt: skip
    assert _run(run_id).error["code"] == "retries_exhausted"
    assert delays == [1, 2]


def test_retry_keeps_identity_and_does_not_rerun_completed_stages(env, sent):
    """AC6: same run and snapshot, completed stages skipped, failed stage attempt 2."""
    calls = {"partition": 0, "chunk": 0}
    checkpoints = []

    def partition(ctx):
        calls["partition"] += 1
        return StageResult(counts={}, artifact_refs=[])

    def chunk(ctx):
        calls["chunk"] += 1
        checkpoints.append(ctx.checkpoint)
        if ctx.attempt == 1:
            ctx.save_checkpoint({"done": 4})
            raise ValueError("boom")
        return StageResult(counts={}, artifact_refs=[])

    run_id = _launch(env, {"partition": partition, "chunk": chunk})
    pipeline.run_pipeline_task(run_id)
    before = _run(run_id)
    with session_scope() as s:
        hash_before = s.get(RunSnapshot, before.snapshot_id).hash
    assert before.status == "failed"

    retried = pipeline.retry_run(run_id)
    assert retried.status == "retrying" and retried.attempt == 2
    pipeline.run_pipeline_task(run_id)
    after = _run(run_id)
    with session_scope() as s:
        assert s.get(RunSnapshot, after.snapshot_id).hash == hash_before
    assert (after.id, after.snapshot_id, after.status) == (
        run_id, before.snapshot_id, "completed",
    )  # fmt: skip
    assert calls == {"partition": 1, "chunk": 2}
    assert checkpoints == [None, {"done": 4}]
    assert [r[1:] for r in _rows(run_id) if r[0] == "chunk"] == [
        (1, "failed"), (2, "completed"),
    ]  # fmt: skip
    assert "run.retrying" in [t for _, t in _events(run_id)]
    assert len(sent) == 2


def test_retry_of_a_completed_run_is_refused(env, sent):
    """A completed run cannot be retried."""
    run_id = _launch(env, {})
    pipeline.run_pipeline_task(run_id)
    with pytest.raises(ApiError) as exc:
        pipeline.retry_run(run_id)
    assert (exc.value.status_code, exc.value.code) == (409, "run_not_retryable")


def test_cancel_while_running_stops_at_the_next_check(env, sent):
    """AC7: the in-flight row and run end cancelled, later stages never start."""
    started = threading.Event()
    ran = []

    def partition(ctx):
        started.set()
        while True:
            ctx.check_cancelled()
            time.sleep(0.01)

    run_id = _launch(
        env,
        {"partition": partition, "chunk": lambda ctx: ran.append(1) or _stage()(ctx)},
    )
    worker = threading.Thread(target=pipeline.run_pipeline_task, args=(run_id,))
    worker.start()
    assert started.wait(10)
    assert pipeline.cancel_run(run_id).cancel_requested is True
    worker.join(10)
    assert not ran
    assert _run(run_id).status == "cancelled"
    assert [r for r in _rows(run_id) if r[0] in ("partition", "chunk")] == [
        ("chunk", 1, "pending"), ("partition", 1, "cancelled"),
    ]  # fmt: skip
    assert _events(run_id)[-1][1] == "run.cancelled"
    with session_scope() as s:
        assert (
            s.scalar(
                select(Document.status).where(Document.id == str(uuid.UUID(int=0)))
            )
            == "uploaded"
        )


def test_cancel_before_start_is_final_and_the_task_exits_at_the_claim(env, sent):
    """AC7: a pending run cancels directly and a later delivery does nothing."""
    ran = []
    run_id = _launch(env, {"partition": lambda ctx: ran.append(1) or _stage()(ctx)})
    assert pipeline.cancel_run(run_id).status == "cancelled"
    pipeline.run_pipeline_task(run_id)
    assert not ran and _run(run_id).status == "cancelled"


def test_cancelling_a_completed_run_is_refused(env, sent):
    """AC7: a finished run answers 409 run_terminal."""
    run_id = _launch(env, {})
    pipeline.run_pipeline_task(run_id)
    with pytest.raises(ApiError) as exc:
        pipeline.cancel_run(run_id)
    assert (exc.value.status_code, exc.value.code) == (409, "run_terminal")


def test_a_cancelled_run_can_be_retried_and_resumes_from_its_checkpoint(env, sent):
    """AC6/AC7: a checkpoint saved before cancel is the next attempt's input."""
    seen = []
    started = threading.Event()

    def partition(ctx):
        seen.append(ctx.checkpoint)
        if ctx.attempt == 1:
            ctx.save_checkpoint({"done": 7})
            started.set()
            while True:
                ctx.check_cancelled()
                time.sleep(0.01)
        return StageResult(counts={}, artifact_refs=[])

    run_id = _launch(env, {"partition": partition})
    worker = threading.Thread(target=pipeline.run_pipeline_task, args=(run_id,))
    worker.start()
    assert started.wait(10)
    pipeline.cancel_run(run_id)
    worker.join(10)
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert seen == [None, {"done": 7}]
    assert _run(run_id).status == "completed"


def test_heartbeat_advances_during_a_long_stage(env, sent, monkeypatch):
    """The heartbeat thread keeps updating heartbeat_at while a stage runs."""
    monkeypatch.setattr(get_settings(), "pipeline_heartbeat_interval_s", 0.05)
    beats = []

    def slow(ctx):
        beats.append(_run(ctx.run_id).heartbeat_at)
        time.sleep(0.4)
        beats.append(_run(ctx.run_id).heartbeat_at)
        return StageResult(counts={}, artifact_refs=[])

    run_id = _launch(env, {"partition": slow})
    pipeline.run_pipeline_task(run_id)
    assert beats[1] > beats[0]
    assert isinstance(beats[0], datetime) and beats[0].tzinfo is UTC


def test_a_stage_error_stores_its_own_text(env, sent, delays):
    """AC10: StageError text (cause and fix) becomes the run message (a ValueError keeps the generic one, above)."""

    def broken(ctx):
        raise pipeline.StageError("The PDF is corrupt. Upload a valid copy.")

    run_id = _launch(env, {"partition": broken})
    pipeline.run_pipeline_task(run_id)
    error = _run(run_id).error
    assert (error["code"], error["message"]) == (
        "stage_failed",
        "The PDF is corrupt. Upload a valid copy.",
    )


def test_ctx_write_runs_in_the_owned_transaction_and_is_a_no_op_once_superseded(
    env, sent
):
    """A stage row written through ctx.write lands for the owner and not after a newer attempt took over."""
    seen = []

    def count(s):
        seen.append(s.scalar(select(PipelineRun.attempt)))

    def partition(ctx):
        ctx.write(count)

        def stale(s):
            s.execute(
                update(PipelineRun)
                .where(PipelineRun.id == ctx.run_id)
                .values(heartbeat_at=datetime(2000, 1, 1, tzinfo=UTC))
            )

        write_with_retry(stale)
        assert pipeline.reconcile()["requeued"] == 1
        ctx.write(count)
        return StageResult(counts={}, artifact_refs=[])

    run_id = _launch(env, {"partition": partition})
    pipeline.run_pipeline_task(run_id)
    assert seen == [1]


def test_a_worker_superseded_by_a_newer_attempt_writes_nothing_and_stops(env, sent):
    """After a reconcile bumps the attempt, the old worker's stage write, checkpoint, event and final transition are no-ops."""
    ran = []

    def partition(ctx):
        def stale(s):
            s.execute(
                update(PipelineRun)
                .where(PipelineRun.id == ctx.run_id)
                .values(heartbeat_at=datetime(2000, 1, 1, tzinfo=UTC))
            )

        write_with_retry(stale)
        assert pipeline.reconcile()["requeued"] == 1
        ctx.save_checkpoint({"stale": True})
        ctx.emit("chunk.progress", {"stale": True})
        return StageResult(counts={"n": 1}, artifact_refs=[])

    run_id = _launch(
        env,
        {"partition": partition, "chunk": lambda ctx: ran.append(1) or _stage()(ctx)},
    )
    pipeline.run_pipeline_task(run_id)
    run = _run(run_id)
    assert (run.status, run.attempt, ran) == ("retrying", 2, [])
    with session_scope() as s:
        row = s.scalars(
            select(StageExecution).where(StageExecution.stage == "partition")
        ).one()
    assert (row.status, row.checkpoint, row.error["code"]) == (
        "failed",
        None,
        "worker_lost",
    )
    assert "chunk.progress" not in [t for _, t in _events(run_id)]


def test_a_busy_database_does_not_kill_the_heartbeat(env, sent, monkeypatch):
    """One DatabaseBusy in the heartbeat thread is logged and the next beat still lands."""
    monkeypatch.setattr(get_settings(), "pipeline_heartbeat_interval_s", 0.05)
    real = pipeline.write_with_retry
    busy = []

    def flaky(fn, **kw):
        if threading.current_thread() is not threading.main_thread() and not busy:
            busy.append(1)
            raise DatabaseBusy("locked")
        return real(fn, **kw)

    monkeypatch.setattr(pipeline, "write_with_retry", flaky)
    beats = []

    def slow(ctx):
        beats.append(_run(ctx.run_id).heartbeat_at)
        time.sleep(0.5)
        beats.append(_run(ctx.run_id).heartbeat_at)
        return StageResult(counts={}, artifact_refs=[])

    run_id = _launch(env, {"partition": slow})
    pipeline.run_pipeline_task(run_id)
    assert busy and beats[1] > beats[0]
    assert _run(run_id).status == "completed"


def test_document_status_follows_the_run(env, sent):
    """The document is processing while running and ready after completion."""
    seen = []

    def partition(ctx):
        with session_scope() as s:
            seen.append(
                s.scalar(
                    select(Document.status).where(Document.id == str(uuid.UUID(int=0)))
                )
            )
        return StageResult(counts={}, artifact_refs=[])

    run_id = _launch(env, {"partition": partition})
    pipeline.run_pipeline_task(run_id)
    with session_scope() as s:
        assert (
            s.scalar(
                select(Document.status).where(Document.id == str(uuid.UUID(int=0)))
            )
            == "ready"
        )
    assert seen == ["processing"]


def test_fake_stages_follow_their_control_files_and_write_checked_artifacts(
    env, sent, delays, storage_root
):
    """The test stages retry on a control file, report real counts and hash their artifacts."""
    control = storage_root / "test-stages"
    control.mkdir(parents=True)
    (control / "chunk.json").write_text('{"transient_failures": 1, "items": 3}')
    run_id = _launch(env, fake_stages.FAKE_STAGES)
    pipeline.run_pipeline_task(run_id)
    assert _run(run_id).status == "completed"
    with session_scope() as s:
        row = s.scalars(
            select(StageExecution).where(
                StageExecution.run_id == run_id,
                StageExecution.stage == "chunk",
                StageExecution.attempt == 2,
            )
        ).one()
        snapshot = s.get(RunSnapshot, _run(run_id).snapshot_id).canonical
    assert row.counts == {"items": 3}
    ref = row.artifact_refs[0]
    body = (storage_root / ref["path"]).read_bytes()
    assert (
        hashlib.sha256(body).hexdigest() == ref["sha256"] and len(body) == ref["bytes"]
    )
    assert json.loads(body)["config_hash"] == snapshot["config"]["hash"]
    assert [t for _, t in _events(run_id)].count("chunk.progress") == 3
