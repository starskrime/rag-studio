from math import ceil

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.runs import RUN_ROWS, RunOut, run_out
from app.db import session_scope
from app.ingestion.pipeline import PIPELINE_ORDER
from app.models import (
    Chunk,
    Document,
    DocumentVersion,
    IndexVariant,
    KnowledgeBase,
    PipelineRun,
    StageExecution,
)

router = APIRouter(tags=["overview"])

RECENT = 10


class StageMetric(BaseModel):
    stage: str
    runs: int
    p50_ms: int
    p95_ms: int


class IngestionOverview(BaseModel):
    counts: dict[str, int]
    runs_by_status: dict[str, int]
    recent_runs: list[RunOut]
    recent_failures: list[dict]
    stage_metrics: list[StageMetric | None]


def percentile(values: list[int], q: float) -> int | None:
    """Nearest-rank percentile; None for no values (SQLite has no percentile)."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[ceil(q * len(ordered)) - 1]


@router.get("/overview/ingestion")
def ingestion_overview(knowledge_base_id: str | None = None) -> IngestionOverview:
    in_kb = (
        [Document.knowledge_base_id == knowledge_base_id] if knowledge_base_id else []
    )
    run_scope = (
        select(PipelineRun.id)
        .join(DocumentVersion, DocumentVersion.id == PipelineRun.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(*in_kb)
    )
    with session_scope() as session:

        def count(table, *where) -> int:
            return session.scalar(select(func.count()).select_from(table).where(*where))

        counts = {
            "knowledge_bases": count(
                KnowledgeBase,
                *([KnowledgeBase.id == knowledge_base_id] if in_kb else []),
            ),
            "documents": count(Document, *in_kb),
            "chunks": count(Chunk, Chunk.run_id.in_(run_scope)),
            "index_variants": count(
                IndexVariant,
                *(
                    [IndexVariant.knowledge_base_id == knowledge_base_id]
                    if in_kb
                    else []
                ),
            ),
        }
        by_status = dict(
            session.execute(
                select(PipelineRun.status, func.count())
                .where(PipelineRun.id.in_(run_scope))
                .group_by(PipelineRun.status)
            ).all()
        )
        recent = session.execute(
            RUN_ROWS.where(*in_kb).order_by(PipelineRun.created_at.desc()).limit(RECENT)
        ).all()
        failures = session.execute(
            select(StageExecution)
            .where(
                StageExecution.status == "failed", StageExecution.run_id.in_(run_scope)
            )
            .order_by(StageExecution.finished_at.desc())
            .limit(RECENT)
        ).scalars()
        durations: dict[str, list[int]] = {}
        for stage, ms in session.execute(
            select(StageExecution.stage, StageExecution.duration_ms).where(
                StageExecution.status == "completed",
                StageExecution.duration_ms.is_not(None),
                StageExecution.run_id.in_(run_scope),
            )
        ):
            durations.setdefault(stage, []).append(ms)
        return IngestionOverview(
            counts=counts,
            runs_by_status=by_status,
            recent_runs=[run_out(r) for r in recent],
            recent_failures=[
                {
                    "run_id": f.run_id,
                    "stage": f.stage,
                    "error": f.error,
                    "at": f.finished_at,
                }
                for f in failures
            ],
            stage_metrics=[
                StageMetric(
                    stage=s,
                    runs=len(durations[s]),
                    p50_ms=percentile(durations[s], 0.5),
                    p95_ms=percentile(durations[s], 0.95),
                )
                if s in durations
                else None
                for s in PIPELINE_ORDER
            ],
        )
