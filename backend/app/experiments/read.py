"""Experiment read side: list, detail with counts from GROUP BY, and per-question results."""

from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import (
    RESULT_STATUSES,
    EvaluationCase,
    EvaluationResult,
    EvaluationRun,
    Experiment,
    ExperimentVariant,
)
from app.pipeline_config import not_found

FAILED_LIMIT = 100


def get_experiment(session: Session, experiment_id: str) -> Experiment:
    experiment = session.get(Experiment, experiment_id)
    if experiment is None:
        raise not_found("The experiment")
    return experiment


def filled(counts: dict[str, int]) -> dict[str, int]:
    return {status: counts.get(status, 0) for status in RESULT_STATUSES}


def counts(session: Session, experiment_id: str) -> dict[str, int]:
    """Result rows of the experiment per status, every status present."""
    return filled(
        dict(
            session.execute(
                select(EvaluationResult.status, func.count())
                .where(EvaluationResult.experiment_id == experiment_id)
                .group_by(EvaluationResult.status)
            ).all()
        )
    )


def spend(session: Session, experiment_id: str) -> tuple[int, Decimal | None]:
    """LLM calls of the finished rows and their cost so far (None when a succeeded row is unpriced)."""
    costs = session.scalars(
        select(EvaluationResult.cost_usd).where(
            EvaluationResult.experiment_id == experiment_id,
            EvaluationResult.status == "succeeded",
        )
    ).all()
    llm_calls = session.scalar(
        select(
            func.coalesce(func.sum(EvaluationResult.usage["llm_calls"].as_integer()), 0)
        ).where(
            EvaluationResult.experiment_id == experiment_id,
            EvaluationResult.status.in_(("succeeded", "failed")),
        )
    )
    return llm_calls, None if None in costs else sum(map(Decimal, costs), Decimal(0))


def planned_results(experiment: Experiment) -> int:
    manifest = experiment.manifest
    return (
        len(manifest["variants"])
        * experiment.repetitions
        * len(manifest["dataset"]["cases"])
    )


def experiment_detail(session: Session, experiment: Experiment) -> dict:
    """The manifest, variants and runs with per-status counts, failed rows, cost so far and the budget block."""
    by_run: dict[str, dict[str, int]] = {}
    for run_id, status, n in session.execute(
        select(
            EvaluationResult.evaluation_run_id, EvaluationResult.status, func.count()
        )
        .where(EvaluationResult.experiment_id == experiment.id)
        .group_by(EvaluationResult.evaluation_run_id, EvaluationResult.status)
    ):
        by_run.setdefault(run_id, {})[status] = n
    runs = session.scalars(
        select(EvaluationRun)
        .where(EvaluationRun.experiment_id == experiment.id)
        .order_by(EvaluationRun.experiment_variant_id, EvaluationRun.repetition)
    ).all()
    by_variant: dict[str, dict[str, int]] = {}
    for run in runs:
        for status, n in by_run.get(run.id, {}).items():
            total = by_variant.setdefault(run.experiment_variant_id, {})
            total[status] = total.get(status, 0) + n
    variants = session.scalars(
        select(ExperimentVariant)
        .where(ExperimentVariant.experiment_id == experiment.id)
        .order_by(ExperimentVariant.position)
    ).all()
    failed = session.execute(
        select(
            EvaluationResult.experiment_variant_id,
            EvaluationResult.repetition,
            EvaluationResult.case_id,
            EvaluationResult.error_code,
            EvaluationResult.error_message,
            EvaluationResult.attempt,
        )
        .where(
            EvaluationResult.experiment_id == experiment.id,
            EvaluationResult.status == "failed",
        )
        .order_by(EvaluationResult.finished_at, EvaluationResult.id)
        .limit(FAILED_LIMIT)
    ).mappings()
    llm_calls, cost = spend(session, experiment.id)
    ceiling = experiment.cost_ceiling_usd
    return {
        "id": experiment.id,
        "name": experiment.name,
        "status": experiment.status,
        "dataset_version_id": experiment.dataset_version_id,
        "manifest": experiment.manifest,
        "manifest_hash": experiment.manifest_hash,
        "source_manifest_hash": experiment.source_manifest_hash,
        "repetitions": experiment.repetitions,
        "case_concurrency": experiment.case_concurrency,
        "include_followups": experiment.include_followups,
        "cancel_requested": experiment.cancel_requested,
        "created_at": experiment.created_at,
        "started_at": experiment.started_at,
        "finished_at": experiment.finished_at,
        "error": experiment.error,
        "planned": planned_results(experiment),
        "counts": counts(session, experiment.id),
        "variants": [
            {
                "id": v.id,
                "label": v.label,
                "position": v.position,
                "index_variant_id": v.index_variant_id,
                "retrieval_snapshot_id": v.retrieval_snapshot_id,
                "generation_snapshot_id": v.generation_snapshot_id,
                "judge_snapshot_id": v.judge_snapshot_id,
                "factors": v.factors,
                "counts": filled(by_variant.get(v.id, {})),
            }
            for v in variants
        ],
        "evaluation_runs": [
            {
                "id": r.id,
                "experiment_variant_id": r.experiment_variant_id,
                "repetition": r.repetition,
                "status": r.status,
                "started_at": r.started_at,
                "finished_at": r.finished_at,
                "counts": filled(by_run.get(r.id, {})),
            }
            for r in runs
        ],
        "failed_results": [dict(row) for row in failed],
        "cost_so_far": None if cost is None else float(cost),
        "budget": {
            "max_llm_calls": experiment.max_llm_calls,
            "llm_calls": llm_calls,
            "cost_ceiling_usd": None if ceiling is None else float(ceiling),
        },
    }


def list_experiments(
    session: Session,
    *,
    status: str | None,
    dataset_version_id: str | None,
    limit: int,
    offset: int,
) -> dict:
    """Newest first, with the planned total and the succeeded count of each."""
    query = select(Experiment)
    if status:
        query = query.where(Experiment.status == status)
    if dataset_version_id:
        query = query.where(Experiment.dataset_version_id == dataset_version_id)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.order_by(Experiment.created_at.desc(), Experiment.id)
        .limit(limit)
        .offset(offset)
    ).all()
    succeeded = dict(
        session.execute(
            select(EvaluationResult.experiment_id, func.count())
            .where(
                EvaluationResult.experiment_id.in_([e.id for e in rows]),
                EvaluationResult.status == "succeeded",
            )
            .group_by(EvaluationResult.experiment_id)
        ).all()
    )
    return {
        "items": [
            {
                "id": e.id,
                "name": e.name,
                "status": e.status,
                "dataset_version_id": e.dataset_version_id,
                "variants": len(e.manifest["variants"]),
                "repetitions": e.repetitions,
                "cases": len(e.manifest["dataset"]["cases"]),
                "planned": planned_results(e),
                "succeeded": succeeded.get(e.id, 0),
                "created_at": e.created_at,
                "started_at": e.started_at,
                "finished_at": e.finished_at,
            }
            for e in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def list_results(
    session: Session,
    experiment: Experiment,
    *,
    variant_id: str | None,
    status: str | None,
    case_id: str | None,
    limit: int,
    offset: int,
) -> dict:
    """Full result rows in plan order (variant, repetition, case position), filtered and paged."""
    query = (
        select(EvaluationResult)
        .join(
            ExperimentVariant,
            ExperimentVariant.id == EvaluationResult.experiment_variant_id,
        )
        .join(
            EvaluationCase,
            and_(
                EvaluationCase.version_id == experiment.dataset_version_id,
                EvaluationCase.case_id == EvaluationResult.case_id,
            ),
        )
        .where(EvaluationResult.experiment_id == experiment.id)
    )
    for column, value in (
        (EvaluationResult.experiment_variant_id, variant_id),
        (EvaluationResult.status, status),
        (EvaluationResult.case_id, case_id),
    ):
        if value:
            query = query.where(column == value)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.order_by(
            ExperimentVariant.position,
            EvaluationResult.repetition,
            EvaluationCase.position,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "items": [
            {c.key: getattr(r, c.key) for c in EvaluationResult.__table__.columns}
            for r in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
