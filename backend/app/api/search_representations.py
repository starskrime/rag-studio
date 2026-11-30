from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.db import session_scope
from app.ingestion.pipeline import get_run
from app.ingestion.summarize import summary
from app.models import Chunk, SearchRepresentationRow

router = APIRouter(tags=["search-representations"])

EXCERPT_CHARS = 300


class RepresentationItem(BaseModel):
    """One chunk's search text outcome. `ai_input` and `ai_output` stay out: T12 owns them."""

    chunk_id: str
    ordinal: int
    status: str
    representation_type: str
    skip_reason: str | None
    original_excerpt: str
    search_excerpt: str | None
    warnings: list
    model: str | None
    provider_model: str | None
    usage: dict | None
    duration_ms: int | None
    cost: float | None
    currency: str | None
    cache_hit: bool
    attempt: int
    error: dict | None


class RepresentationPage(BaseModel):
    items: list[RepresentationItem]
    total: int
    limit: int
    offset: int
    counts: dict


@router.get("/pipeline-runs/{run_id}/search-representations")
def list_search_representations(
    run_id: str,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Literal["completed", "skipped", "failed"] | None = None,
) -> RepresentationPage:
    row = SearchRepresentationRow
    where = [row.run_id == run_id] + ([row.status == status] if status else [])
    with session_scope() as session:
        get_run(session, run_id)
        total = session.scalar(select(func.count()).select_from(row).where(*where))
        found = session.execute(
            select(row, Chunk.ordinal, Chunk.original_text)
            .join(Chunk, Chunk.id == row.chunk_id)
            .where(*where)
            .order_by(Chunk.ordinal)
            .limit(limit)
            .offset(offset)
        ).all()
        items = [
            RepresentationItem(
                **{
                    k: getattr(r, k)
                    for k in RepresentationItem.model_fields
                    if hasattr(r, k)
                },
                ordinal=ordinal,
                original_excerpt=original[:EXCERPT_CHARS],
                search_excerpt=r.search_text[:EXCERPT_CHARS] if r.search_text else None,
            )
            for r, ordinal, original in found
        ]
    return RepresentationPage(
        items=items, total=total, limit=limit, offset=offset, counts=summary(run_id)
    )
