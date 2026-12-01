import asyncio
import logging
import time
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.errors import ApiError
from app.ingestion.index import ENCODING
from app.models import RunSnapshot
from app.prompts import encoding_for
from app.retrieval.search import (
    VectorFilters,
    check_search_rate,
    embed_query,
    metric_semantics,
    resolve_variant,
    typed_where,
)
from app.vector_store import live_store

router = APIRouter(tags=["retrieval"])
log = logging.getLogger(__name__)


class SearchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    knowledge_base_id: str
    index_variant_id: str = Field(min_length=1)
    query: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(8, ge=1)
    mode: Literal["raw"] = "raw"
    filters: VectorFilters = VectorFilters()


class SearchResult(BaseModel):
    rank: int
    record_id: str
    chunk_id: str
    distance: float
    document: str
    metadata: dict
    chunk_url: str


class SearchResponse(BaseModel):
    query: str
    mode: Literal["raw"]
    index_variant: dict
    metric: dict
    top_k: int
    results: list[SearchResult]
    embedding: dict
    latency_ms: dict


@router.post("/retrieval/search")
async def search(body: SearchBody) -> SearchResponse:
    ceiling = get_settings().search_top_k_max
    if body.top_k > ceiling:
        raise ApiError(
            "validation_error", f"top_k is at most {ceiling}.", 422, {"max": ceiling}
        )
    started = time.perf_counter()

    def load() -> tuple:  # the session closes before any model or Chroma call
        with session_scope() as session:
            variant = resolve_variant(
                session, body.knowledge_base_id, body.index_variant_id
            )
            where = typed_where(
                session, body.knowledge_base_id, variant.id, body.filters
            )
            snapshot = session.scalar(
                select(RunSnapshot.canonical).where(
                    RunSnapshot.id == variant.ingestion_snapshot_id
                )
            )
        return variant, where, snapshot

    variant, where, snapshot = await asyncio.to_thread(load)
    store, (_, configuration) = await asyncio.to_thread(live_store, variant)
    check_search_rate()  # only a resolvable KB and variant uses the quota
    vector = await embed_query(variant, snapshot, body.query)
    embedded = time.perf_counter()
    found = await asyncio.to_thread(
        store.similarity_search_by_vector_with_relevance_scores,
        vector,
        body.top_k,
        filter=where,
    )
    done = time.perf_counter()
    space = configuration["hnsw"][
        "space"
    ]  # the collection's real space wins over the variant column
    log.info(
        "raw search query_len=%d top_k=%d results=%d",
        len(body.query),
        body.top_k,
        len(found),
    )
    return SearchResponse(
        query=body.query,
        mode=body.mode,
        index_variant={
            "id": variant.id,
            "collection_name": variant.collection_name,
            "embedding_model": variant.embedding_model,
            "dimensions": variant.embedding_dimensions,
        },
        metric={"name": space, "semantics": metric_semantics(space)},
        top_k=body.top_k,
        results=[
            SearchResult(
                rank=rank,
                record_id=doc.id,
                chunk_id=doc.id,
                distance=distance,
                document=doc.page_content,
                metadata=doc.metadata,
                chunk_url=f"/chunks/{doc.id}",
            )
            for rank, (doc, distance) in enumerate(found, 1)
        ],
        embedding={
            "tokens_estimated": len(encoding_for(ENCODING).encode(body.query)),
            "estimated": True,
        },
        latency_ms={
            "embed": round((embedded - started) * 1000),
            "search": round((done - embedded) * 1000),
            "total": round((done - started) * 1000),
        },
    )
