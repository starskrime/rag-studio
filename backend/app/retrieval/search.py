import asyncio
import logging
import time
from collections import deque
from datetime import UTC, datetime
from itertools import pairwise
from math import ceil
from typing import Literal

import openai
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import chat_model, connection_error, embedding_model
from app.api.knowledge_bases import get_kb_or_404
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.ingestion.index import ENCODING, embedding_spec
from app.ingestion.summarize import failure_values
from app.local_models import local_problem
from app.models import (
    Artifact,
    Chunk,
    Document,
    DocumentVersion,
    IndexVariant,
    IndexVariantDocument,
    KbChatSelection,
    RetrievalRun,
    RunSnapshot,
)
from app.pipeline_config import latest_default_version
from app.prompts import encoding_for, render
from app.retrieval.context import EvidenceItem, bound_history, select_evidence
from app.snapshots import create_snapshot
from app.storage import safe_path
from app.vector_store import live_store

log = logging.getLogger(__name__)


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


def check_search_rate(local: bool = False) -> None:
    """Allow SEARCH_RATE_PER_MINUTE searches per rolling minute, since each one is a paid embedding call.
    A missing OPENAI_API_KEY is a 503 first, so it never spends quota; a local-model raw search needs no key.
    shortcut: the window is per API process, so several workers multiply the limit; a shared store is the upgrade."""
    settings = get_settings()
    if (
        not local
        and not settings.rag_fake_ai
        and not settings.openai_api_key.get_secret_value()
    ):
        raise ApiError(
            "openai_not_configured", "OPENAI_API_KEY is not configured.", 503
        )
    now = time.monotonic()
    while _search_times and now - _search_times[0] >= 60:
        _search_times.popleft()
    if len(_search_times) >= settings.search_rate_per_minute:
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
    model, dimensions = embedding_spec(snapshot)
    cfg = snapshot["config"]["effective"]["embedding"]
    if model.startswith("hf:"):
        caps = snapshot["models"]["embedding"]["capabilities"]
        if problem := await asyncio.to_thread(local_problem, caps):
            raise ApiError("local_embeddings_unavailable", problem, 503)
        query = caps["query_prefix"] + query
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
        error = model.startswith("conn:") and connection_error(exc)
        raise ApiError(
            *(error or ("embedding_failed", "The embedding provider failed.")), 502
        ) from exc
    if len(vector) != variant.embedding_dimensions:
        raise ApiError(
            "dimension_mismatch",
            "The query vector does not match the index dimensions.",
            409,
            {"expected": variant.embedding_dimensions, "got": len(vector)},
        )
    return vector


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class EvidenceResponse(BaseModel):
    retrieval_run_id: str
    query: str
    rewritten_query: str | None
    rewrite: dict
    metric: dict
    top_k: int
    score_threshold: float | None
    candidates: list[dict]
    sources: list[EvidenceItem]
    budgets: dict
    metrics: dict
    retrieval_snapshot_id: str


async def rewrite_query(canonical: dict, history: list[dict], question: str) -> dict:
    """One standalone search query from the bounded history, with the call record `{model, rendered_messages,
    usage, error}`. A failed or unusable rewrite returns `query=None` and the error; the caller falls back."""
    model = canonical["models"]["rewrite"]
    params = model["applied_params"]
    rendered = render(
        {**canonical["prompts"]["query_rewrite"], "purpose": "query_rewrite"},
        {
            "history": "\n".join(f"{m['role']}: {m['content']}" for m in history),
            "question": question,
        },
    )
    settings = get_settings()
    llm = chat_model(
        model["id"],
        timeout=settings.rewrite_timeout_s,
        max_retries=1,
        max_completion_tokens=params["rewrite_max_output_tokens"],
        **(
            {}
            if params["rewrite_temperature"] is None
            else {"temperature": params["rewrite_temperature"]}
        ),
    )
    record = {
        "model": model["id"],
        "rendered_messages": rendered,
        "usage": None,
        "error": None,
    }
    try:
        reply = await llm.ainvoke(
            [SystemMessage(rendered["system"]), HumanMessage(rendered["user"])]
        )
    except openai.OpenAIError as exc:
        return {"query": None, "record": {**record, "error": failure_values(exc)}}
    record["usage"] = reply.usage_metadata
    text = " ".join(str(reply.content).split())
    if not text or len(text) > settings.rewrite_query_max_chars:
        problem = "empty" if not text else "too long"
        record["error"] = {
            "code": "invalid_rewrite",
            "message": f"The rewritten query is {problem}.",
        }
        text = None
    return {"query": text, "record": record}


def resolve_chunks(
    kb_id: str, variant_id: str, chunk_ids: list[str]
) -> tuple[dict[str, dict], dict[str, str]]:
    """Original chunks for Chroma hits, re-checked against SQLite: the chunk must belong to the KB and to the
    variant's manifest, whatever the vector metadata says. Returns the chunk dicts `select_evidence` takes and
    `{chunk_id: reason}` for hits that are gone (`chunk_unavailable`) or foreign (`scope_mismatch`).
    A plain function so the poisoned-record test can call it with the filter bypassed."""
    with session_scope() as session:
        rows = session.execute(
            select(Chunk, Document, DocumentVersion)
            .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(Chunk.id.in_(chunk_ids))
        ).all()
        manifest = {
            (version_id, run_id)
            for version_id, run_id in session.execute(
                select(
                    IndexVariantDocument.document_version_id,
                    IndexVariantDocument.run_id,
                ).where(
                    IndexVariantDocument.variant_id == variant_id,
                    IndexVariantDocument.removed_at.is_(None),
                )
            )
        }
        artifact_ids = {
            r["artifact_id"] for chunk, _, _ in rows for r in chunk.asset_refs
        }
        artifacts = {
            a.id: a
            for a in session.scalars(
                select(Artifact).where(Artifact.id.in_(artifact_ids))
            )
        }
    chunks: dict[str, dict] = {}
    dropped = {i: "chunk_unavailable" for i in chunk_ids}
    for chunk, document, version in rows:
        if (
            document.knowledge_base_id != kb_id
            or (
                chunk.document_version_id,
                chunk.run_id,
            )
            not in manifest
        ):
            log.error(
                "retrieval scope mismatch chunk_id=%s variant=%s", chunk.id, variant_id
            )
            dropped[chunk.id] = "scope_mismatch"
            continue
        del dropped[chunk.id]
        assets = []
        for ref in chunk.asset_refs:
            row = artifacts.get(ref["artifact_id"])
            assets.append(
                {
                    "asset_id": ref["artifact_id"],
                    "kind": ref["kind"],
                    "page": row and row.page_number,
                    "bbox_pts": row and row.bbox_pts,
                    "url": f"/api/v1/artifacts/{ref['artifact_id']}",
                    "path": row.relative_path if row else "",
                    "mime": row.mime if row else "",
                    # a missing file or row is shown as unavailable, never an error (AC12)
                    "available": bool(row) and safe_path(row.relative_path).is_file(),
                }
            )
        chunks[chunk.id] = {
            "original_text": chunk.original_text,
            "table_html": chunk.table_html,
            "content_hash": chunk.content_hash,
            "document": {
                "id": document.id,
                "filename": document.filename,
                "version_id": version.id,
            },
            "section_path": chunk.section_path,
            "pages": chunk.pages,
            "assets": assets,
        }
    return chunks, dropped


async def retrieve(
    kb_id: str,
    variant_id: str,
    query: str,
    *,
    filters: VectorFilters | None = None,
    history: list[HistoryMessage] | None = None,
    config_version_id: str | None = None,
    rewrite_prompt_version_id: str | None = None,
    overrides: dict | None = None,
    message_id: str | None = None,
    snapshot_id: str | None = None,
) -> EvidenceResponse:
    """Embed the (maybe rewritten) query with the variant's model, search its collection, resolve hits to original
    chunks, select evidence under the budgets and persist the run. No DB transaction is open during a model,
    Chroma or file call; a failure raises its HTTP error and writes no run."""
    started = time.perf_counter()

    def load(session: Session) -> tuple:
        variant = resolve_variant(session, kb_id, variant_id)
        if variant.status != "ready":
            raise ApiError(
                "variant_not_ready", "The variant is not ready for evidence.", 409
            )
        if snapshot_id:
            snapshot = session.get(RunSnapshot, snapshot_id)
            if (
                snapshot is None
                or snapshot.kind != "retrieval"
                or snapshot.canonical["index_variant_id"] != variant.id
            ):
                raise ApiError(
                    "snapshot_mismatch",
                    "The snapshot is not a retrieval snapshot of this variant.",
                    409,
                )
        else:
            snapshot = create_snapshot(
                session,
                kind="retrieval",
                config_version_id=config_version_id
                or latest_default_version(session).id,
                prompt_version_ids=(
                    {"query_rewrite": rewrite_prompt_version_id}
                    if rewrite_prompt_version_id
                    else None
                ),
                index_variant_id=variant.id,
                overrides=overrides,
            )
        ingestion = session.scalar(
            select(RunSnapshot.canonical).where(
                RunSnapshot.id == variant.ingestion_snapshot_id
            )
        )
        return (
            variant,
            typed_where(session, kb_id, variant.id, filters or VectorFilters()),
            ingestion,
            snapshot.id,
            snapshot.canonical,
        )

    variant, where, ingestion, snapshot_id, canonical = await asyncio.to_thread(
        write_with_retry, load
    )
    cfg = canonical["config"]["effective"]["retrieval"]

    t = {"start": time.perf_counter()}
    bounded = (
        bound_history(
            [m.model_dump() for m in history or []],
            cfg["history_turns"],
            cfg["history_max_tokens"],
        )
        if cfg["rewrite_enabled"]
        else []
    )
    status = "no_history" if cfg["rewrite_enabled"] else "disabled"
    rewritten = record = None
    if bounded:
        rewrite = await rewrite_query(canonical, bounded, query)
        rewritten, record = rewrite["query"], rewrite["record"]
        status = "failed_fallback" if record["error"] else "rewritten"
    text = rewritten or query
    t["rewrite"] = time.perf_counter()
    vector = await embed_query(variant, ingestion, text)
    t["embed"] = time.perf_counter()
    store, (_, configuration) = await asyncio.to_thread(live_store, variant)
    found = await asyncio.to_thread(
        store.similarity_search_by_vector_with_relevance_scores,
        vector,
        cfg["top_k"],
        filter=where,
    )
    t["search"] = time.perf_counter()
    limit = cfg["score_threshold"]
    candidates = [
        {
            "rank": rank,
            "chunk_id": doc.id,
            "distance": distance,
            "dropped_reason": "above_distance_threshold"
            if limit is not None and distance > limit
            else None,
        }
        for rank, (doc, distance) in enumerate(found, 1)
    ]
    chunks, dropped = await asyncio.to_thread(
        resolve_chunks,
        kb_id,
        variant.id,
        [c["chunk_id"] for c in candidates if not c["dropped_reason"]],
    )
    for cand in candidates:
        cand["dropped_reason"] = cand["dropped_reason"] or dropped.get(cand["chunk_id"])
    t["resolve"] = time.perf_counter()
    selection = select_evidence(
        candidates,
        chunks,
        token_budget=cfg["context_token_budget"],
        max_images=cfg["image_budget"],
    )
    t["assemble"] = time.perf_counter()
    space = configuration["hnsw"][
        "space"
    ]  # the collection's real space wins over the variant column
    metrics = {
        "latency_ms": {
            **{
                name: round((end - begin) * 1000)
                for (_, begin), (name, end) in pairwise(t.items())
            },
            "total": round((t["assemble"] - started) * 1000),
        },
        "counts": selection.counts,
    }
    metric = {"name": space, "semantics": metric_semantics(space)}
    sources = [item.model_dump() for item in selection.items]

    def persist(session: Session) -> str:
        run = RetrievalRun(
            message_id=message_id,
            knowledge_base_id=kb_id,
            index_variant_id=variant.id,
            query=query,
            rewritten_query=rewritten,
            rewrite_status=status,
            rewrite_prompt_version_id=record
            and canonical["prompts"]["query_rewrite"]["version_id"],
            rewrite_usage=record,
            embedding_model=variant.embedding_model,
            embedding_tokens_estimated=len(encoding_for(ENCODING).encode(text)),
            metric=metric,
            top_k=cfg["top_k"],
            score_threshold=limit,
            candidates=selection.candidates,
            selected_sources=sources,
            budgets=selection.budgets,
            metrics=metrics,
            config={**cfg, "overrides": canonical["overrides"]},
            retrieval_snapshot_id=snapshot_id,
            status="completed",
            created_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        return run.id

    run_id = await asyncio.to_thread(write_with_retry, persist)
    log.info(
        "evidence search kb=%s variant=%s candidates=%d selected=%d",
        kb_id,
        variant.id,
        len(candidates),
        len(selection.items),
    )
    return EvidenceResponse(
        retrieval_run_id=run_id,
        query=query,
        rewritten_query=rewritten,
        rewrite={
            "status": status,
            "prompt_version_id": record
            and canonical["prompts"]["query_rewrite"]["version_id"],
            "usage": record and record["usage"],
            "error": record and record["error"],
        },
        metric=metric,
        top_k=cfg["top_k"],
        score_threshold=limit,
        candidates=selection.candidates,
        sources=selection.items,
        budgets=selection.budgets,
        metrics=metrics,
        retrieval_snapshot_id=snapshot_id,
    )
