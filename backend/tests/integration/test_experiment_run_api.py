"""Run, retry and cancel routes over a migrated file DB; the broker is a recorder and no task runs."""
# ruff: noqa: F811

from sqlalchemy import func, select, update

from app.db import session_scope, write_with_retry
from app.models import EvaluationResult, EvaluationRun, Experiment, ExperimentEvent
from tests.integration.test_experiment_create_api import (  # noqa: F401 (fixtures)
    URL,
    api,
    body,
    count,
    dataset,
    error,
    ids,
)


def create(api, ids) -> str:
    return api.post(URL, json=body(ids)).json()["id"]


def set_status(experiment_id: str, status: str) -> None:
    write_with_retry(
        lambda s: s.execute(
            update(Experiment)
            .where(Experiment.id == experiment_id)
            .values(status=status)
        )
    )


def row_counts(experiment_id: str) -> dict[str, int]:
    with session_scope() as s:
        return dict(
            s.execute(
                select(EvaluationResult.status, func.count())
                .where(EvaluationResult.experiment_id == experiment_id)
                .group_by(EvaluationResult.status)
            ).all()
        )


def test_run_creates_all_pending_rows(api, ids, sent):
    """AC9: 202 and V x R x C pending rows exist before any work; a second click on the queued experiment is a 200 that adds no rows and sends the idempotent task again."""
    experiment_id = create(api, ids)
    assert count(EvaluationResult) == 0
    r = api.post(f"{URL}/{experiment_id}/run")
    assert (r.status_code, r.json()["status"], r.json()["planned"]) == (
        202,
        "queued",
        12,
    )
    assert row_counts(experiment_id) == {"pending": 12}
    assert count(EvaluationRun) == 4
    assert sent == [("app.run_experiment", {"args": [experiment_id]})]
    assert r.json()["counts"]["pending"] == 12
    again = api.post(f"{URL}/{experiment_id}/run")
    assert again.status_code == 200 and len(sent) == 2 and count(EvaluationResult) == 12
    with session_scope() as s:
        statuses = s.scalars(
            select(ExperimentEvent.payload["status"].as_string()).order_by(
                ExperimentEvent.sequence
            )
        ).all()
    assert statuses == ["draft", "queued"]


def test_run_of_a_finished_or_running_experiment(api, ids, sent):
    """A finished experiment cannot be run again (409 already_finished); a running one is a 200 no-op, and retry_failed there is 409 still_running."""
    experiment_id = create(api, ids)
    api.post(f"{URL}/{experiment_id}/run")
    set_status(experiment_id, "completed")
    assert error(api.post(f"{URL}/{experiment_id}/run")) == (409, "already_finished")
    retry = api.post(f"{URL}/{experiment_id}/run?retry_failed=true")
    assert error(retry) == (409, "already_finished")
    set_status(experiment_id, "budget_stopped")
    retry = api.post(f"{URL}/{experiment_id}/run?retry_failed=true")
    assert error(retry) == (409, "already_finished")
    set_status(experiment_id, "running")
    assert api.post(f"{URL}/{experiment_id}/run").status_code == 200
    retry = api.post(f"{URL}/{experiment_id}/run?retry_failed=true")
    assert error(retry) == (409, "still_running")
    assert len(sent) == 1


def test_retry_requeues_only_failed_and_cancelled_rows(api, ids, sent):
    """Retry flips failed and cancelled rows to pending, keeps succeeded rows and attempts, queues and enqueues."""
    experiment_id = create(api, ids)
    api.post(f"{URL}/{experiment_id}/run")

    def mark(s):
        rows = s.scalars(select(EvaluationResult).order_by(EvaluationResult.id)).all()
        for row, status in zip(
            rows, ["succeeded"] * 6 + ["failed"] * 3 + ["cancelled"] * 3, strict=True
        ):
            row.status, row.attempt = status, 1
        s.execute(update(Experiment).values(status="completed_with_failures"))

    write_with_retry(mark)
    r = api.post(f"{URL}/{experiment_id}/run?retry_failed=true")
    assert (r.status_code, r.json()["status"]) == (202, "queued")
    assert row_counts(experiment_id) == {"succeeded": 6, "pending": 6}
    with session_scope() as s:
        assert set(s.scalars(select(EvaluationResult.attempt))) == {1}
    assert len(sent) == 2


def test_cancel_transitions(api, ids, sent):
    """Cancel flags a queued experiment (202), is 409 not_started on a draft and 409 already_finished on a terminal one."""
    experiment_id = create(api, ids)
    assert error(api.post(f"{URL}/{experiment_id}/cancel")) == (409, "not_started")
    api.post(f"{URL}/{experiment_id}/run")
    r = api.post(f"{URL}/{experiment_id}/cancel")
    assert (r.status_code, r.json()["cancel_requested"]) == (202, True)
    set_status(experiment_id, "cancelled")
    assert error(api.post(f"{URL}/{experiment_id}/cancel")) == (409, "already_finished")
    assert api.post(f"{URL}/nope/run").status_code == 404


def test_results_without_view_are_the_raw_rows(api, ids, sent):
    """T17 regression: the results route without `view` returns the raw rows, the same as view=rows."""
    experiment_id = create(api, ids)
    api.post(f"{URL}/{experiment_id}/run")
    plain = api.get(f"{URL}/{experiment_id}/results").json()
    assert plain["total"] > 0 and "answer" in plain["items"][0]
    assert api.get(f"{URL}/{experiment_id}/results?view=rows").json() == plain
