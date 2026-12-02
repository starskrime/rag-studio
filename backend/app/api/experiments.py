from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.experiments.plan import ExperimentIn, create_experiment, preview_experiment
from app.experiments.read import (
    experiment_detail,
    get_experiment,
    list_experiments,
    list_results,
)
from app.models import EXPERIMENT_STATUSES, RESULT_STATUSES

router = APIRouter(tags=["experiments"])
Db = Annotated[Session, Depends(get_session)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.post("/experiments")
def post_experiment(
    body: ExperimentIn,
    response: Response,
    session: Db,
    dry_run: bool = False,
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=128)] = None,
) -> dict:
    """Preview the plan (200), or freeze it as a draft (201; 200 when the Idempotency-Key was seen)."""
    if dry_run:
        return preview_experiment(body)
    experiment_id, created = create_experiment(body, idempotency_key)
    response.status_code = 201 if created else 200
    return experiment_detail(session, get_experiment(session, experiment_id))


@router.get("/experiments")
def get_experiments(
    session: Db,
    status: Literal[*EXPERIMENT_STATUSES] | None = None,
    dataset_version_id: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> dict:
    return list_experiments(
        session,
        status=status,
        dataset_version_id=dataset_version_id,
        limit=limit,
        offset=offset,
    )


@router.get("/experiments/{experiment_id}")
def get_experiment_detail(experiment_id: str, session: Db) -> dict:
    return experiment_detail(session, get_experiment(session, experiment_id))


@router.get("/experiments/{experiment_id}/results")
def get_experiment_results(
    experiment_id: str,
    session: Db,
    variant_id: str | None = None,
    status: Literal[*RESULT_STATUSES] | None = None,
    case_id: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> dict:
    return list_results(
        session,
        get_experiment(session, experiment_id),
        variant_id=variant_id,
        status=status,
        case_id=case_id,
        limit=limit,
        offset=offset,
    )
