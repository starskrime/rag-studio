import asyncio
import logging
import time
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.errors import ApiError
from app.ingestion.index import ENCODING, embedding_spec
from app.models import Chunk, RetrievalRun, RunSnapshot
from app.prompts import encoding_for
from app.retrieval.search import (
    EvidenceResponse,
    HistoryMessage,
    VectorFilters,
    check_search_rate,
    embed_query,
    metric_semantics,
    resolve_variant,
    retrieve,
    typed_where,
)
from app.vector_store import live_store

router = APIRouter(tags=["retrieval"])
log = logging.getLogger(__name__)


EVIDENCE_ONLY = {
    "history",
    "config_version_id",
    "query_rewrite_prompt_version_id",
    "score_threshold",
    "context_token_budget",
    "max_images",
}


class SearchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    knowledge_base_id: str
    index_variant_id: str = Field(min_length=1)
    query: str = Field(min_length=1, max_length=4000)
    top_k: int | None = Field(None, ge=1)
    mode: Literal["raw", "evidence"] = "raw"
    filters: VectorFilters = VectorFilters()
    # evidence only; they become retrieval overrides and are validated and recorded by the snapshot
    history: list[HistoryMessage] = Field(default_factory=list, max_length=20)
    config_version_id: str | None = None
    query_rewrite_prompt_version_id: str | None = None
    score_threshold: float | None = Field(None, ge=0)
    context_token_budget: int | None = Field(None, ge=1)
    max_images: int | None = Field(None, ge=0)

    @model_validator(mode="after")
    def evidence_only_fields(self) -> "SearchBody":
        sent = self.model_fields_set & EVIDENCE_ONLY
        if self.mode == "raw" and sent:
            raise ValueError(f"{sorted(sent)} need mode 'evidence'")
        return self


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
async def search(body: SearchBody) -> SearchResponse | EvidenceResponse:
    ceiling = get_settings().search_top_k_max
    if body.top_k and body.top_k > ceiling:
        raise ApiError(
            "validation_error", f"top_k is at most {ceiling}.", 422, {"max": ceiling}
        )
    if body.mode == "evidence":
        sent = {
            "top_k": body.top_k,
            "score_threshold": body.score_threshold,
            "context_token_budget": body.context_token_budget,
            "image_budget": body.max_images,
        }
        check_search_rate()
        return await retrieve(
            body.knowledge_base_id,
            body.index_variant_id,
            body.query,
            filters=body.filters,
            history=body.history,
            config_version_id=body.config_version_id,
            rewrite_prompt_version_id=body.query_rewrite_prompt_version_id,
            overrides={"retrieval": {k: v for k, v in sent.items() if v is not None}},
        )
    top_k = body.top_k or 8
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
    # only a resolvable KB and variant uses the quota; a local model or connection needs no OpenAI key
    check_search_rate(embedding_spec(snapshot)[0].startswith(("hf:", "conn:")))
    vector = await embed_query(variant, snapshot, body.query)
    embedded = time.perf_counter()
    found = await asyncio.to_thread(
        store.similarity_search_by_vector_with_relevance_scores,
        vector,
        top_k,
        filter=where,
    )
    done = time.perf_counter()
    space = configuration["hnsw"][
        "space"
    ]  # the collection's real space wins over the variant column
    log.info(
        "raw search query_len=%d top_k=%d results=%d",
        len(body.query),
        top_k,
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
        top_k=top_k,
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


@router.get("/retrieval-runs/{run_id}")
async def retrieval_run(run_id: str) -> dict:
    def load() -> dict:
        with session_scope() as session:
            run = session.get(RetrievalRun, run_id)
            if run is None:
                raise ApiError(
                    "retrieval_run_not_found", "The retrieval run does not exist.", 404
                )
            row = {c.name: getattr(run, c.name) for c in RetrievalRun.__table__.columns}
            alive = set(
                session.scalars(
                    select(Chunk.id).where(
                        Chunk.id.in_([s["chunk_id"] for s in run.selected_sources])
                    )
                )
            )
        row["selected_sources"] = [
            {**s, "evidence_available": s["chunk_id"] in alive}
            for s in row["selected_sources"]
        ]
        return row

    return await asyncio.to_thread(load)
