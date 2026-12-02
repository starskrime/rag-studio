from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from app.db import get_session, write_with_retry
from app.errors import ApiError
from app.evaluation.judge import start_judge
from app.evaluation.reports import columns_of, effective_scores, judge_block, reviews_of
from app.experiments.read import get_experiment
from app.models import EvaluationJudgment, EvaluationReview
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
