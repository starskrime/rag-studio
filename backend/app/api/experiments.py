from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sse import tail_events
from app.config import get_settings
from app.db import get_session, session_scope
from app.evaluation.reports import (
    SORT_KEYS,
    aggregate,
    case_drilldown,
    cases_grid,
    ensure_metrics,
)
from app.experiments.plan import ExperimentIn, create_experiment, preview_experiment
from app.experiments.read import (
    experiment_detail,
    get_experiment,
    list_experiments,
    list_results,
)
from app.experiments.run import TERMINAL, cancel_experiment, start_experiment
from app.models import (
    EXPERIMENT_STATUSES,
    MODALITIES,
    RESULT_STATUSES,
    ExperimentEvent,
)

EVENT_BATCH = 200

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
    view: Literal["rows", "aggregate", "cases"] = "rows",
    variant_id: str | None = None,
    status: Literal[*RESULT_STATUSES] | None = None,
    case_id: str | None = None,
    modality: Literal[*MODALITIES] | None = None,
    category: str | None = None,
    answerable: bool | None = None,
    question_id: str | None = None,
    sort: Literal[*SORT_KEYS] | None = None,
    order: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Limit = 50,
    limit: Limit = 50,
    offset: Offset = 0,
) -> dict:
    """`rows` are the raw result rows (T17); `aggregate` and `cases` are the metric views over the filtered cases."""
    if view == "rows":
        return list_results(
            session,
            get_experiment(session, experiment_id),
            variant_id=variant_id,
            status=status,
            case_id=case_id,
            limit=limit,
            offset=offset,
        )
    ensure_metrics(experiment_id)
    experiment = get_experiment(session, experiment_id)
    filters = {
        k: v
        for k, v in {
            "variant_id": variant_id,
            "modality": modality,
            "category": category,
            "answerable": answerable,
            "question_id": question_id,
        }.items()
        if v is not None
    }
    if view == "aggregate":
        return aggregate(session, experiment, filters, sort, order)
    return cases_grid(session, experiment, filters, page, page_size)


@router.get("/experiments/{experiment_id}/results/cases/{case_id}")
def get_case_drilldown(experiment_id: str, case_id: str, session: Db) -> dict:
    ensure_metrics(experiment_id)
    return case_drilldown(session, get_experiment(session, experiment_id), case_id)


@router.post("/experiments/{experiment_id}/run", status_code=202)
def run_experiment(
    experiment_id: str, response: Response, session: Db, retry_failed: bool = False
) -> dict:
    """Queue the experiment (202); 200 when it is already queued or running."""
    response.status_code = start_experiment(experiment_id, retry_failed)
    return experiment_detail(session, get_experiment(session, experiment_id))


@router.post("/experiments/{experiment_id}/cancel", status_code=202)
def cancel(experiment_id: str, session: Db) -> dict:
    cancel_experiment(experiment_id)
    return experiment_detail(session, get_experiment(session, experiment_id))


def read_status(experiment_id: str) -> str:
    with session_scope() as session:
        return get_experiment(session, experiment_id).status


def read_events(experiment_id: str, after: int) -> list[ExperimentEvent]:
    with session_scope() as session:
        return list(
            session.scalars(
                select(ExperimentEvent)
                .where(
                    ExperimentEvent.experiment_id == experiment_id,
                    ExperimentEvent.sequence > after,
                )
                .order_by(ExperimentEvent.sequence)
                .limit(EVENT_BATCH)
            )
        )


def existing_experiment(experiment_id: str) -> str:
    """Refuse an unknown experiment before the stream starts: headers are sent with the first event."""
    read_status(experiment_id)
    return experiment_id


@router.get("/experiments/{experiment_id}/events", response_class=EventSourceResponse)
async def stream_events(
    experiment_id: Annotated[str, Depends(existing_experiment)],
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> AsyncIterator[ServerSentEvent]:
    async for event in tail_events(
        lambda: read_status(experiment_id),
        lambda after: read_events(experiment_id, after),
        TERMINAL,
        last_event_id or 0,
        get_settings().pipeline_sse_poll_s,
    ):
        yield event
