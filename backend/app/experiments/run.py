"""Experiment run side: status derivation, start (rows before enqueue), cancel and per-status counts."""

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db import write_with_retry
from app.errors import ApiError
from app.events import append_event
from app.experiments.read import get_experiment
from app.models import (
    EvaluationResult,
    EvaluationRun,
    Experiment,
    ExperimentEvent,
    ExperimentVariant,
)
from app.worker import celery_app

TERMINAL = (
    "completed",
    "completed_with_failures",
    "cancelled",
    "budget_stopped",
    "failed",
)
RETRYABLE = ("completed_with_failures", "failed", "cancelled", "budget_stopped")


def derive_status(counts: dict[str, int], cancelled: bool, budget_hit: bool) -> str:
    """Spec 6.1: cancel wins, then budget, then any failed row; rows left open without either mean the loop broke."""
    if cancelled:
        return "cancelled"
    if budget_hit:
        return "budget_stopped"
    if counts["failed"]:
        return "completed_with_failures"
    if counts["pending"] or counts["running"]:
        return "failed"
    return "completed"


def set_status(session: Session, experiment: Experiment, status: str, **fields) -> None:
    experiment.status = status
    for name, value in fields.items():
        setattr(experiment, name, value)
    append_event(
        session,
        ExperimentEvent,
        "experiment_id",
        experiment.id,
        "experiment_status",
        {"status": status},
    )


def start_experiment(experiment_id: str, retry_failed: bool) -> int:
    """Queue a draft (all V x R x C rows first) or re-queue the unfinished rows of an ended one.

    Returns the HTTP status: 202 when it was queued, 200 when it already was."""

    def start(session: Session) -> int:
        experiment = get_experiment(session, experiment_id)
        status = experiment.status
        if status in ("queued", "running"):
            if retry_failed and status == "running":
                raise ApiError("still_running", "The experiment is running.", 409)
            return 200
        if status == "draft":
            cases = [c["case_id"] for c in experiment.manifest["dataset"]["cases"]]
            variants = session.scalars(
                select(ExperimentVariant.id).where(
                    ExperimentVariant.experiment_id == experiment_id
                )
            ).all()
            session.execute(
                insert(EvaluationRun).on_conflict_do_nothing(),
                [
                    {
                        "experiment_id": experiment_id,
                        "experiment_variant_id": v,
                        "repetition": r,
                    }
                    for v in variants
                    for r in range(1, experiment.repetitions + 1)
                ],
            )
            runs = session.execute(
                select(
                    EvaluationRun.id,
                    EvaluationRun.experiment_variant_id,
                    EvaluationRun.repetition,
                ).where(EvaluationRun.experiment_id == experiment_id)
            ).all()
            session.execute(
                insert(EvaluationResult).on_conflict_do_nothing(),
                [
                    {
                        "evaluation_run_id": run_id,
                        "experiment_id": experiment_id,
                        "experiment_variant_id": variant_id,
                        "repetition": repetition,
                        "case_id": case_id,
                    }
                    for run_id, variant_id, repetition in runs
                    for case_id in cases
                ],
            )
        elif not retry_failed or status not in RETRYABLE:
            raise ApiError("already_finished", "The experiment already finished.", 409)
        else:
            # Attempt and error fields stay readable until the row is claimed again.
            session.execute(
                update(EvaluationResult)
                .where(
                    EvaluationResult.experiment_id == experiment_id,
                    EvaluationResult.status.in_(("failed", "cancelled")),
                )
                .values(status="pending")
            )
            session.execute(
                update(EvaluationRun)
                .where(
                    EvaluationRun.experiment_id == experiment_id,
                    EvaluationRun.status != "completed",
                )
                .values(status="pending", finished_at=None)
            )
        set_status(
            session, experiment, "queued", cancel_requested=False, finished_at=None
        )
        return 202

    code = write_with_retry(start)
    if code == 202:
        celery_app.send_task("app.run_experiment", args=[experiment_id])
    return code


def cancel_experiment(experiment_id: str) -> None:
    """Flag a queued or running experiment; the task honours it at its next check."""

    def cancel(session: Session) -> None:
        experiment = get_experiment(session, experiment_id)
        if experiment.status == "draft":
            raise ApiError("not_started", "The experiment has not started.", 409)
        if experiment.status in TERMINAL:
            raise ApiError("already_finished", "The experiment already finished.", 409)
        experiment.cancel_requested = True

    write_with_retry(cancel)


def run_experiment_task(experiment_id: str) -> None:
    """The worker loop arrives in Task 6."""
    raise NotImplementedError
