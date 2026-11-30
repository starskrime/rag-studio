"""Recovery against real processes: a Celery worker killed with SIGKILL, the API lifespan
reconciler, double delivery and redelivery, all on real Redis and a file SQLite."""

import json
import os
import signal
import time

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.ingestion import pipeline
from app.ingestion.fake_stages import FAKE_STAGES
from app.ingestion.pipeline import cancel_run, launch_run, reconcile
from app.models import (
    Outbox,
    PipelineEvent,
    PipelineRun,
    PromptVersion,
    RunSnapshot,
    StageExecution,
)
from app.prompts import get_default_version_id, save_version, set_default
from app.worker import celery_app

DEAD_BROKER = "redis://localhost:1/9"


@pytest.fixture(autouse=True)
def _stages(monkeypatch, env, pipeline_env):
    """Fake stages in the test process too, so launch_run plans the same rows."""
    monkeypatch.setattr(pipeline, "STAGES", dict(FAKE_STAGES))


@pytest.fixture
def slow_embed(storage_root):
    """Steer the fake embed stage (read by the worker process): items x sleep seconds."""

    def steer(items: int, sleep_s: float) -> None:
        control = storage_root / "test-stages" / "embed.json"
        control.parent.mkdir(parents=True, exist_ok=True)
        control.write_text(json.dumps({"items": items, "sleep_s": sleep_s}))

    return steer


def _launch(env, key="k") -> str:
    return launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key=key
    )[0].id


def _run(run_id) -> PipelineRun:
    with session_scope() as s:
        return s.get(PipelineRun, run_id)


def _wait(condition, what: str, timeout: float = 40):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := condition():
            return value
        time.sleep(0.2)
    raise AssertionError(f"timed out waiting for {what}")


def _stage_rows(run_id, stage="embed") -> list[StageExecution]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(StageExecution)
                .where(StageExecution.run_id == run_id, StageExecution.stage == stage)
                .order_by(StageExecution.attempt)
            )
        )


def _events(run_id) -> list[PipelineEvent]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(PipelineEvent)
                .where(PipelineEvent.run_id == run_id)
                .order_by(PipelineEvent.sequence)
            )
        )


def _kill_mid_embed(run_id, start_worker) -> None:
    """Start a worker, wait until embed has saved a checkpoint, SIGKILL its whole group."""
    worker = start_worker()
    _wait(
        lambda: (
            (rows := _stage_rows(run_id)) and (rows[-1].checkpoint or {}).get("done")
        ),
        "an embed checkpoint",
    )
    os.killpg(worker.pid, signal.SIGKILL)
    worker.wait()


def test_outbox_row_survives_a_dead_broker_and_the_api_reconciler_enqueues_it(
    env, point_broker, start_api, start_worker, slow_embed
):
    """AC2: a run created with Redis down stays pending; the real API loop enqueues it once."""
    slow_embed(1, 0)
    point_broker(DEAD_BROKER)
    run_id = _launch(env)
    with session_scope() as s:
        assert (
            s.scalar(select(Outbox.status).where(Outbox.run_id == run_id)) == "pending"
        )
    start_api()  # its lifespan loop owns the retry
    start_worker()
    _wait(lambda: _run(run_id).status == "completed", "the run to complete")
    with session_scope() as s:
        statuses = s.scalars(select(Outbox.status).where(Outbox.run_id == run_id)).all()
    assert statuses == ["sent"]


def test_reconcile_enqueues_a_pending_outbox_row_exactly_once(
    env, point_broker, real_redis
):
    """Two passes after the broker returns leave one message in Redis and one sent row."""
    point_broker(DEAD_BROKER)
    run_id = _launch(env)
    point_broker(os.environ["REDIS_URL"])
    first = _wait(lambda: (r := reconcile())["enqueued"] and r, "the grace period")
    assert first["enqueued"] == 1
    assert reconcile() == {"enqueued": 0, "requeued": 0, "failed": 0}
    assert real_redis.llen("celery") == 1
    assert _run(run_id).celery_task_id


def test_killed_worker_resumes_from_checkpoint_after_reconcile(
    env, start_worker, slow_embed
):
    """AC8: kill -9 mid-embed; reconcile requeues, attempt 2 resumes and completes."""
    slow_embed(30, 0.2)
    run_id = _launch(env)
    _kill_mid_embed(run_id, start_worker)
    start_worker()
    result = _wait(lambda: (r := reconcile())["requeued"] and r, "the stale threshold")
    assert result["requeued"] == 1
    _wait(lambda: _run(run_id).status == "completed", "the resumed run to complete")
    run = _run(run_id)
    first, second = _stage_rows(run_id)
    assert run.attempt == 2
    assert (first.attempt, first.status, first.error["code"]) == (
        1,
        "failed",
        "worker_lost",
    )
    assert (second.attempt, second.status) == (2, "completed")
    progress = [
        e.payload["done"] for e in _events(run_id) if e.event_type == "chunk.progress"
    ]
    retried_at = next(
        e.sequence for e in _events(run_id) if e.event_type == "run.retrying"
    )
    resumed = [
        e.payload["done"]
        for e in _events(run_id)
        if e.event_type == "chunk.progress" and e.sequence > retried_at
    ]
    assert resumed[0] > 1 and resumed[-1] == 30 and len(progress) < 60
    retrying = next(e for e in _events(run_id) if e.event_type == "run.retrying")
    assert retrying.payload == {"attempt": 2, "reason": "worker_lost"}


def test_run_fails_worker_lost_at_the_attempt_bound(
    env, monkeypatch, start_worker, slow_embed
):
    """AC8: with the attempt bound reached, a lost worker ends the run failed/worker_lost."""
    monkeypatch.setenv("PIPELINE_RUN_MAX_ATTEMPTS", "1")
    get_settings.cache_clear()
    slow_embed(30, 0.2)
    run_id = _launch(env)
    _kill_mid_embed(run_id, start_worker)
    result = _wait(lambda: (r := reconcile())["failed"] and r, "the stale threshold")
    run = _run(run_id)
    assert (result["requeued"], run.status, run.error["code"]) == (
        0,
        "failed",
        "worker_lost",
    )
    assert _stage_rows(run_id)[-1].status == "failed"


def test_cancelled_run_is_not_resurrected_after_a_worker_loss(
    env, start_worker, slow_embed, real_redis
):
    """A cancel requested before the kill ends cancelled; nothing is requeued."""
    slow_embed(30, 0.2)
    run_id = _launch(env)
    _kill_mid_embed(run_id, start_worker)
    cancel_run(run_id)
    result = _wait(
        lambda: (
            (r := reconcile())["failed"]
            + r["requeued"]
            + (_run(run_id).status == "cancelled")
            and r
        ),
        "the reconciler",
    )
    assert result == {"enqueued": 0, "requeued": 0, "failed": 0}
    assert _run(run_id).status == "cancelled"
    assert _stage_rows(run_id)[-1].status == "cancelled"
    assert reconcile()["requeued"] == 0


def test_live_heartbeat_keeps_a_long_run_from_being_requeued(
    env, start_worker, slow_embed
):
    """A running run whose heartbeat stays fresh survives past the stale threshold."""
    slow_embed(30, 0.3)
    run_id = _launch(env)
    start_worker()
    _wait(lambda: _run(run_id).status == "running", "the run to start")
    time.sleep(
        4.5
    )  # longer than PIPELINE_STALE_RUN_S=3: only the heartbeat keeps it alive
    assert reconcile() == {"enqueued": 0, "requeued": 0, "failed": 0}
    assert _run(run_id).attempt == 1
    _wait(lambda: _run(run_id).status == "completed", "the run to complete")


def test_double_delivery_runs_each_stage_once(env, start_worker, slow_embed, tmp_path):
    """AC9: the same task delivered twice to a two-process worker executes every stage once."""
    slow_embed(10, 0.2)
    run_id = _launch(env)
    celery_app.send_task("app.run_pipeline", args=[run_id], task_id="second-delivery")
    start_worker()
    _wait(
        lambda: (
            sum(
                p.read_bytes().count(b"succeeded in")
                for p in tmp_path.glob("worker-*.log")
            )
            == 2
        ),
        "both deliveries to finish",
    )
    assert _run(run_id).status == "completed"
    with session_scope() as s:
        rows = s.execute(
            select(
                StageExecution.stage, StageExecution.attempt, StageExecution.status
            ).where(StageExecution.run_id == run_id)
        ).all()
    assert sorted(tuple(r) for r in rows) == sorted(
        (stage, 1, "completed")
        for stage in ("upload", "partition", "chunk", "classify", "embed")
    )
    sequences = [e.sequence for e in _events(run_id)]
    assert sequences == list(range(1, len(sequences) + 1))


def test_worker_process_reads_the_snapshot_not_the_edited_prompt(
    env, start_worker, storage_root
):
    """AC3: a prompt edited after enqueue is invisible to the real worker's artifacts."""
    run_id = _launch(env)
    with session_scope() as s:
        snapshot = s.get(RunSnapshot, _run(run_id).snapshot_id).canonical
        old_id = get_default_version_id(s, "search_text")
        version = s.get(PromptVersion, old_id)
        prompt_id, template = version.prompt_id, version.template

    def edit(s):
        new = save_version(
            s, prompt_id, template={k: v + " edited" for k, v in template.items()},
            restore_from_version_id=None, parent_id=old_id, note=None,
            expected_latest_id=old_id,
        )  # fmt: skip
        set_default(s, "search_text", new.id)
        return new.id

    assert write_with_retry(edit) != old_id
    start_worker()
    _wait(lambda: _run(run_id).status == "completed", "the run to complete")
    artifact = json.loads(
        (storage_root / "runs" / run_id / "embed" / "result.json").read_text()
    )
    assert (
        artifact["search_text_version_id"]
        == snapshot["prompts"]["search_text"]["version_id"]
        == old_id
    )


def test_a_frozen_worker_that_wakes_after_a_takeover_changes_nothing(
    env, start_worker, slow_embed, tmp_path
):
    """SIGSTOP a real worker child mid-embed: the reconciler requeues, the other child finishes the run, and the woken child writes nothing."""
    slow_embed(30, 0.2)
    run_id = _launch(env)
    start_worker()
    frozen = _wait(
        lambda: next(
            (
                e.payload["pid"]
                for e in _events(run_id)
                if e.event_type == "chunk.progress"
            ),
            None,
        ),
        "the first embed progress",
    )
    os.kill(frozen, signal.SIGSTOP)
    _wait(lambda: reconcile()["requeued"], "the stale threshold")
    _wait(lambda: _run(run_id).status == "completed", "the second attempt to complete")
    os.kill(frozen, signal.SIGCONT)
    _wait(
        lambda: (
            sum(
                p.read_bytes().count(b"succeeded in")
                for p in tmp_path.glob("worker-*.log")
            )
            == 2
        ),
        "the woken delivery to exit",
    )
    events = _events(run_id)
    retried_at = next(e.sequence for e in events if e.event_type == "run.retrying")
    assert [r.status for r in _stage_rows(run_id)] == ["failed", "completed"]
    assert [e.event_type for e in events].count("run.completed") == 1
    assert _run(run_id).status == "completed"
    assert not [
        e for e in events if e.sequence > retried_at and e.payload.get("pid") == frozen
    ]
