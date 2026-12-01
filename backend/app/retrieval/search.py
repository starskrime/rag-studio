import time
from collections import deque
from math import ceil
from typing import Literal

import openai
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import embedding_model
from app.api.knowledge_bases import get_kb_or_404
from app.config import get_settings
from app.errors import ApiError
from app.ingestion.index import embedding_spec
from app.models import DocumentVersion, IndexVariant, KbChatSelection


class VectorFilters(BaseModel):
    """The only filters a client may send; the Chroma `where` is built from these, never taken from a request."""

    model_config = ConfigDict(extra="forbid")

    modality: Literal["text_only", "image", "table", "formula"] | None = None
    document_id: str | None = None
    document_version_id: str | None = None
    page: int | None = None
    representation_type: Literal["original_text", "ai_search_text"] | None = None


def typed_where(
    session: Session, kb_id: str, variant_id: str, filters: VectorFilters
) -> dict:
    """A `$and` that always starts with the KB and variant ids, so a record of another KB never matches."""
    clauses: list[dict] = []
    if filters.modality:
        flag = (
            "text_only"
            if filters.modality == "text_only"
            else f"has_{filters.modality}"
        )
        clauses.append({flag: True})
    if filters.representation_type:
        clauses.append({"representation_type": filters.representation_type})
    if filters.document_version_id:
        # Chroma stores the version number, not the id.
        version = session.get(DocumentVersion, filters.document_version_id)
        if version is None or filters.document_id not in (None, version.document_id):
            clauses.append({"document_id": ""})  # matches nothing
        else:
            clauses += [
                {"document_id": version.document_id},
                {"document_version": version.version_number},
            ]
    elif filters.document_id:
        clauses.append({"document_id": filters.document_id})
    if filters.page is not None:
        clauses += [
            {"page_start": {"$lte": filters.page}},
            {"page_end": {"$gte": filters.page}},
        ]
    return {
        "$and": [
            {"knowledge_base_id": kb_id},
            {"index_variant_id": variant_id},
            *clauses,
        ]
    }


def metric_semantics(space: str) -> str:
    """What Chroma's distance means for each space (chromadb/utils/distance_functions.py)."""
    return {
        "cosine": "distance = 1 - cosine similarity; lower is closer",
        "ip": "distance = 1 - inner product; lower is closer, unbounded unless vectors have unit length",
        "l2": "distance = squared Euclidean distance; lower is closer",
    }[space]


def resolve_variant(
    session: Session, kb_id: str, variant_id: str | None
) -> IndexVariant | None:
    """The requested variant of this KB, else its chat selection, else the newest ready, else the newest
    building one (None when there is none). Another KB's or an unknown id is 404, a purged variant 410."""
    get_kb_or_404(session, kb_id)
    if variant_id:
        variant = session.get(IndexVariant, variant_id)
        if variant is None or variant.knowledge_base_id != kb_id:
            raise ApiError("variant_not_found", "No such index variant.", 404)
    else:
        variant = session.scalar(
            select(IndexVariant)
            .join(KbChatSelection, KbChatSelection.index_variant_id == IndexVariant.id)
            .where(KbChatSelection.knowledge_base_id == kb_id)
        ) or session.scalar(
            select(IndexVariant)
            .where(
                IndexVariant.knowledge_base_id == kb_id,
                IndexVariant.status.in_(("ready", "building")),
            )
            .order_by(
                (IndexVariant.status == "ready").desc(), IndexVariant.revision.desc()
            )
        )
    if variant is not None and variant.status == "purged":
        raise ApiError("variant_purged", "This variant's vectors were purged.", 410)
    return variant


_search_times: deque[float] = deque()


def check_search_rate() -> None:
    """Allow SEARCH_RATE_PER_MINUTE searches per rolling minute, since each one is a paid embedding call.
    shortcut: the window is per API process, so several workers multiply the limit; a shared store is the upgrade."""
    now = time.monotonic()
    while _search_times and now - _search_times[0] >= 60:
        _search_times.popleft()
    if len(_search_times) >= get_settings().search_rate_per_minute:
        wait = ceil(60 - (now - _search_times[0]))
        raise ApiError(
            "rate_limited",
            "Too many searches, retry shortly.",
            429,
            {"retry_after_s": wait},
            {"Retry-After": str(wait)},
        )
    _search_times.append(now)


async def embed_query(variant: IndexVariant, snapshot: dict, query: str) -> list[float]:
    """The query vector from the variant's own embedding model and dimensions (its ingestion snapshot), never the
    current global setting, so it lives in the same space as the stored vectors."""
    settings = get_settings()
    if not settings.rag_fake_ai and not settings.openai_api_key.get_secret_value():
        raise ApiError(
            "openai_not_configured", "OPENAI_API_KEY is not configured.", 503
        )
    model, dimensions = embedding_spec(snapshot)
    cfg = snapshot["config"]["effective"]["embedding"]
    embedder = embedding_model(
        model,
        dimensions,
        batch_size=1,
        timeout_s=cfg["timeout_s"],
        max_retries=cfg["max_retries"],
    )
    try:
        vector = await embedder.aembed_query(query)
    except (
        openai.OpenAIError
    ) as exc:  # the message may echo the request, so it is not forwarded
        raise ApiError(
            "embedding_failed", "The embedding provider failed.", 502
        ) from exc
    if len(vector) != variant.embedding_dimensions:
        raise ApiError(
            "dimension_mismatch",
            "The query vector does not match the index dimensions.",
            409,
            {"expected": variant.embedding_dimensions, "got": len(vector)},
        )
    return vector
