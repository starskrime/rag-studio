from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.knowledge_bases import get_kb_or_404
from app.db import get_session, write_with_retry
from app.errors import ApiError
from app.evaluation.judge import start_judge
from app.evaluation.reports import (
    columns_of,
    effective_scores,
    ensure_metrics,
    export,
    judge_block,
    overview,
    reviews_of,
)
from app.experiments.read import get_experiment
from app.ingestion.pipeline import launch_run
from app.models import Document, DocumentVersion, EvaluationJudgment, EvaluationReview
from app.pipeline_config import not_found

router = APIRouter(tags=["evaluation"])
Db = Annotated[Session, Depends(get_session)]


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correctness: int | None = Field(None, ge=0, le=2)
    faithfulness: int | None = Field(None, ge=0, le=2)
    note: str = Field("", max_length=2000)

    @model_validator(mode="after")
    def not_empty(self) -> "ReviewIn":
        if (
            self.correctness is None
            and self.faithfulness is None
            and not self.note.strip()
        ):
            raise ValueError("Give a score or a note.")
        return self


class DiagnosticIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_version_ids: list[str] = Field(min_length=1)
    config_version_id: str


@router.post("/experiments/{experiment_id}/judge", status_code=202)
def post_judge(experiment_id: str, response: Response, session: Db) -> dict:
    """Judge the succeeded results that have no judgment yet and retry failed ones (202); 200 when nothing is pending."""
    response.status_code = start_judge(experiment_id)
    return judge_block(session, get_experiment(session, experiment_id))


@router.post("/judgments/{judgment_id}/reviews", status_code=201)
def post_review(judgment_id: str, body: ReviewIn) -> dict:
    """Append a human review; it never edits the judge's output."""

    def add(session: Session) -> dict:
        judgment = session.get(EvaluationJudgment, judgment_id)
        if judgment is None:
            raise not_found("The judgment")
        if judgment.status != "succeeded":
            raise ApiError(
                "judgment_not_succeeded",
                "Only a succeeded judgment can be reviewed.",
                409,
            )
        review = EvaluationReview(
            judgment_id=judgment_id, created_at=datetime.now(UTC), **body.model_dump()
        )
        session.add(review)
        session.flush()
        return {
            "review": columns_of(review),
            "scores": effective_scores(
                judgment, reviews_of(session, [judgment_id])[judgment_id]
            ),
        }

    return write_with_retry(add)


@router.get("/experiments/{experiment_id}/export")
def get_export(
    experiment_id: str,
    session: Db,
    format: Literal["csv", "json", "markdown"],
    level: Literal["aggregate", "cases"] = "aggregate",
) -> Response:
    """The experiment as a downloadable report, generated on request."""
    ensure_metrics(experiment_id)
    body, media_type, filename = export(
        session, get_experiment(session, experiment_id), format, level
    )
    return Response(
        body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/evaluation/overview")
def get_overview(session: Db) -> list[dict]:
    """The latest experiments for the Overview card; `[]` when there are none."""
    return overview(session)


@router.post("/knowledge-bases/{kb_id}/diagnostic-baseline", status_code=202)
def post_diagnostic_baseline(kb_id: str, body: DiagnosticIn, session: Db) -> dict:
    """One raw-text-only ingestion run per document version: the baseline variant for experiments."""
    get_kb_or_404(session, kb_id)
    found = set(
        session.scalars(
            select(DocumentVersion.id)
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(
                Document.knowledge_base_id == kb_id,
                DocumentVersion.id.in_(body.document_version_ids),
            )
        )
    )
    if set(body.document_version_ids) - found:
        raise not_found("The document version")
    runs = [
        launch_run(
            document_version_id=dv,
            config_version_id=body.config_version_id,
            diagnostic="raw_text_only",
            idempotency_key=f"diagnostic:{kb_id}:{dv}:{body.config_version_id}",
        )
        for dv in dict.fromkeys(body.document_version_ids)
    ]
    return {"runs": [{"run_id": r.id, "created": created} for r, created in runs]}
