# ruff: noqa: F811
"""An experiment whose Celery worker is SIGKILLed mid-run, on real API and worker processes, Redis, Chroma and a file SQLite."""

import os
import signal
import time

import httpx
from sqlalchemy import func, select, text

from app.config import get_settings
from app.db import session_scope
from app.models import EvaluationResult, Experiment, ExperimentVariant
from tests.integration.test_experiment_create_api import case
from tests.integration.test_experiment_run import declare, make, rows
from tests.integration.test_prepare_embed_stages import embedder  # noqa: F401 (fixture)
from tests.integration.test_retrieval_evidence import variant  # noqa: F401 (fixture)

# [fake-slow] makes the fake answer stream take ~0.5 s, a window to kill inside.
SLOW = [
    case(f"c{n}", question=f"Question {n}? [fake-slow]", **parent)
    for n, parent in ((1, {}), (2, {}), (3, {"parent_case_id": "c1"}))
]


def _wait(condition, what: str, timeout: float = 60, step: float = 0.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := condition():
            return value
        time.sleep(step)
    raise AssertionError(f"timed out waiting for {what}")


def _fingerprint(experiment_id: str) -> dict:
    """What a worker loss must not change: the manifest and each variant's snapshot ids."""
    with session_scope() as s:
        experiment = s.get(Experiment, experiment_id)
        pairs = s.execute(
            select(
                ExperimentVariant.retrieval_snapshot_id,
                ExperimentVariant.generation_snapshot_id,
            ).where(ExperimentVariant.experiment_id == experiment_id)
        ).all()
        return {"manifest": experiment.manifest, "snapshots": sorted(map(tuple, pairs))}


def test_killed_worker_experiment_resumes_without_duplicates_or_lost_successes(
    env, variant, monkeypatch, start_api, start_worker
):
    """AC10: after a real SIGKILL of the worker the experiment still completes with one row per case, successes untouched and the killed row marked worker_lost."""
    for key, value in {
        "RAG_FAKE_AI": "1",
        "EXPERIMENT_CASE_TIMEOUT_S": "4",
        "PIPELINE_RECONCILE_INTERVAL_S": "1",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    declare(variant.id)
    api = httpx.Client(base_url=start_api().removesuffix("/api/v1"))
    experiment_id = make(api, env, variant, cases=SLOW, case_concurrency=1)
    before = _fingerprint(experiment_id)

    worker = start_worker()
    _wait(
        lambda: {"succeeded", "running"} <= {r.status for r in rows(experiment_id)},
        "one row done and one running",
    )
    os.killpg(worker.pid, signal.SIGKILL)
    worker.wait()
    after_kill = {r.id: r for r in rows(experiment_id)}
    done = {
        i: (r.started_at, r.attempt)
        for i, r in after_kill.items()
        if r.status == "succeeded"
    }
    killed = {i for i, r in after_kill.items() if r.status == "running"}
    assert done and killed

    start_worker()
    _wait(
        lambda: (
            api.get(f"/api/v1/experiments/{experiment_id}").json()["status"]
            == "completed"
        ),
        "the experiment to complete after the kill",
    )
    final = rows(experiment_id)
    assert {r.status for r in final} == {"succeeded"}
    assert all((r.started_at, r.attempt) == done[r.id] for r in final if r.id in done)
    assert all(
        "worker_lost" in [a["error_code"] for a in r.attempts]
        for r in final
        if r.id in killed
    )
    with session_scope() as s:
        keys = s.execute(
            select(func.count()).select_from(
                select(
                    EvaluationResult.experiment_variant_id,
                    EvaluationResult.repetition,
                    EvaluationResult.case_id,
                )
                .where(EvaluationResult.experiment_id == experiment_id)
                .distinct()
                .subquery()
            )
        ).one()[0]
        assert s.execute(text("PRAGMA integrity_check")).scalar() == "ok"
    assert keys == len(final) == len(after_kill)
    assert _fingerprint(experiment_id) == before
