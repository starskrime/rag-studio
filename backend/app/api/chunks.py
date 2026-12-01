from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.db import session_scope
from app.ingestion.pipeline import get_run
from app.models import Chunk, SearchRepresentationRow

router = APIRouter(tags=["chunks"])

PREVIEW_CHARS = 200


class ChunkListItem(BaseModel):
    """One original chunk of a run; `original_text` comes from the uploaded document: untrusted data."""

    chunk_id: str
    ordinal: int
    section: str
    pages: list
    modalities: list | None
    summarization_status: str | None
    skipped_reason: str | None
    preview: str


class ChunkPage(BaseModel):
    items: list[ChunkListItem]
    total: int
    limit: int
    offset: int


@router.get("/pipeline-runs/{run_id}/chunks")
def list_run_chunks(
    run_id: str,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    modality: Literal["text", "image", "table", "formula"] | None = None,
) -> ChunkPage:
    rep = SearchRepresentationRow
    # modalities is a JSON text column: values are a closed Literal, so LIKE is exact.
    where = [Chunk.run_id == run_id] + (
        [Chunk.modalities.like(f'%"{modality}"%')] if modality else []
    )
    with session_scope() as session:
        get_run(session, run_id)
        total = session.scalar(select(func.count()).select_from(Chunk).where(*where))
        found = session.execute(
            select(Chunk, rep.status, rep.skip_reason)
            .outerjoin(rep, rep.chunk_id == Chunk.id)
            .where(*where)
            .order_by(Chunk.ordinal)
            .limit(limit)
            .offset(offset)
        ).all()
        items = [
            ChunkListItem(
                chunk_id=c.id,
                ordinal=c.ordinal,
                section=" > ".join(c.section_path),
                pages=c.pages,
                modalities=c.modalities,
                summarization_status=status,
                skipped_reason=reason,
                preview=c.original_text[:PREVIEW_CHARS],
            )
            for c, status, reason in found
        ]
    return ChunkPage(items=items, total=total, limit=limit, offset=offset)
