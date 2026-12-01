import json
from typing import Annotated, Literal
from uuid import UUID

import httpx
import numpy as np
from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.elements import bbox_frac, read_json
from app.db import session_scope
from app.errors import ApiError
from app.ingestion.index import StoredVectors, build_document
from app.ingestion.pipeline import get_run
from app.logging import redact
from app.models import (
    Artifact,
    Chunk,
    Document,
    DocumentVersion,
    IndexRecord,
    IndexVariant,
    IndexVariantDocument,
    PipelineRun,
    RunSnapshot,
    SearchRepresentationRow,
)
from app.vector_store import chroma_store

router = APIRouter(tags=["chunks"])

PREVIEW_CHARS = 200
VECTOR_PREVIEW = 16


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


class ChunkDetail(BaseModel):
    """Everything known about one chunk. Text, table HTML and AI output come from the document or a model: untrusted data."""

    chunk_id: str
    document_id: str
    document_version_id: str
    knowledge_base_id: str
    run_id: str
    section_path: list
    pages: list
    modalities: list | None
    original: dict
    search: dict | None
    ai: dict | None
    langchain_document: dict | None
    embedding: dict
    chroma: dict
    provenance: dict


def unavailable(reason: str) -> dict:
    return {"available": False, "reason": reason}


def search_block(rep: SearchRepresentationRow | None) -> dict | None:
    if rep is None:
        return None
    return {
        "representation_type": rep.representation_type,
        "search_text": rep.search_text,
        "skipped": rep.status == "skipped",
        "skipped_reason": rep.skip_reason,
        "status": rep.status,
    }


def ai_block(rep: SearchRepresentationRow | None) -> dict | None:
    if rep is None:
        return None
    ai_input = rep.ai_input or {}
    messages = {k: v for k, v in ai_input.items() if k != "images"}
    return {
        "status": rep.status,
        "model": rep.model,
        "prompt_version_id": rep.prompt_version_id,
        "rendered_messages": json.loads(redact(json.dumps(messages)))
        if messages
        else None,
        "input_asset_ids": [i["artifact_id"] for i in ai_input.get("images", [])],
        "output": rep.ai_output,
        "usage": rep.usage,
        "cost": rep.cost,
        "currency": rep.currency,
        "duration_ms": rep.duration_ms,
        "cache_hit": rep.cache_hit,
        "error": rep.error,
        "warnings": rep.warnings,
    }


def embedding_block(
    variant: IndexVariant | None, record: IndexRecord | None, include_vector: bool
) -> dict:
    if variant is None:
        return unavailable("no_ready_variant")
    if record is None or record.status != "indexed":
        return unavailable("chunk_not_indexed")
    if variant.status == "purged" or record.vector is None:
        return unavailable("variant_purged")
    vector = np.frombuffer(record.vector, dtype="<f4")
    return {
        "model": variant.embedding_model,
        "dimensions": variant.embedding_dimensions,
        "input_hash": record.embedding_input_hash,
        "token_estimate": record.token_estimate,
        "estimated": True,  # T11 stores tiktoken estimates; the provider's usage is not exposed
        "vector_preview": vector[:VECTOR_PREVIEW].tolist(),
        "norm": float(np.linalg.norm(vector)),
        "vector_available": True,
        **({"vector": vector.tolist()} if include_vector else {}),
    }


def chroma_block(variant: IndexVariant | None, chunk_id: str) -> dict:
    """The stored Chroma record; an unreachable Chroma or a missing id only empties this section."""
    if variant is None:
        return unavailable("no_ready_variant")
    if variant.status not in ("ready", "building"):
        # Chroma would re-create a purged collection on connect
        return unavailable(f"variant_{variant.status}")
    try:
        got = chroma_store(variant, StoredVectors({})).get(
            ids=[chunk_id], include=["documents", "metadatas"]
        )
    except httpx.TransportError:
        return unavailable("chroma_unreachable")
    if not got["ids"]:
        return unavailable("record_missing")
    return {
        "collection_name": variant.collection_name,
        "id": got["ids"][0],
        "document": got["documents"][0],
        "metadata": got["metadatas"][0],
    }


def chunk_detail(
    session, chunk_id: str, variant_id: str | None, include_vector: bool
) -> tuple[ChunkDetail, IndexVariant | None]:
    """The chunk's sections from SQLite and the run's elements file; `chroma` is filled by the caller."""
    found = session.execute(
        select(Chunk, Document, DocumentVersion.version_number, RunSnapshot)
        .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .join(PipelineRun, PipelineRun.id == Chunk.run_id)
        .join(RunSnapshot, RunSnapshot.id == PipelineRun.snapshot_id)
        .where(Chunk.id == chunk_id)
    ).one_or_none()
    if found is None:
        raise ApiError("chunk_not_found", "No such chunk.", 404)
    chunk, document, version_number, snapshot = found
    rep = session.scalar(
        select(SearchRepresentationRow).where(
            SearchRepresentationRow.chunk_id == chunk_id
        )
    )
    if variant_id:
        variant = session.get(IndexVariant, variant_id)
        if variant is None or variant.knowledge_base_id != document.knowledge_base_id:
            raise ApiError("variant_not_found", "No such index variant.", 404)
    else:
        variant = session.scalars(
            select(IndexVariant)
            .join(
                IndexVariantDocument, IndexVariantDocument.variant_id == IndexVariant.id
            )
            .where(
                IndexVariantDocument.run_id == chunk.run_id,
                IndexVariantDocument.removed_at.is_(None),
                IndexVariant.status == "ready",
            )
            .order_by(IndexVariant.revision.desc())
        ).first()
    record = session.get(IndexRecord, (chunk.run_id, chunk_id))

    data = read_json(session, chunk.run_id, "elements_enriched")
    elements = {e["element_id"]: e for e in data["elements"]}
    pages = {p["page_number"]: p for p in data["pages"]}

    def located(element_id: str) -> dict:
        e = elements[element_id]
        return {
            "page": e["page_number"],
            "bbox_frac": bbox_frac(e["bbox_pts"], pages.get(e["page_number"])),
        }

    if record and record.document_json:
        langchain_document = record.document_json
    elif rep and rep.search_text:
        first = chunk.asset_refs[0]["artifact_id"] if chunk.asset_refs else None
        langchain_document = build_document(
            chunk,
            rep,
            (document.id, document.knowledge_base_id, version_number),
            session.scalar(select(Artifact.relative_path).where(Artifact.id == first)),
        )
    else:
        langchain_document = None
    detail = ChunkDetail(
        chunk_id=chunk.id,
        document_id=document.id,
        document_version_id=chunk.document_version_id,
        knowledge_base_id=document.knowledge_base_id,
        run_id=chunk.run_id,
        section_path=chunk.section_path,
        pages=chunk.pages,
        modalities=chunk.modalities,
        original={
            "text": chunk.original_text,
            "table_html": chunk.table_html,
            "content_hash": chunk.content_hash,
            "assets": [
                {
                    "asset_id": a["artifact_id"],
                    "kind": a["kind"],
                    **located(a["element_id"]),
                    "url": f"/api/v1/artifacts/{a['artifact_id']}",
                }
                for a in chunk.asset_refs
            ],
        },
        search=search_block(rep),
        ai=ai_block(rep),
        langchain_document=langchain_document,
        embedding=embedding_block(variant, record, include_vector),
        chroma={},
        provenance={
            "source_elements": [
                {
                    "element_id": i,
                    "category": elements[i]["category"],
                    **located(i),
                    "order": elements[i]["order"],
                    "parent_id": elements[i]["parent_id"],
                }
                for i in dict.fromkeys(r["element_id"] for r in chunk.source_elements)
            ],
            "association_method": ", ".join(
                dict.fromkeys(a["method"] for a in chunk.association)
            ),
            "pipeline_version": chunk.params,
            "snapshot_id": snapshot.id,
            "run_id": chunk.run_id,
            "code_revision": snapshot.canonical.get("code", {}).get("git_revision"),
        },
    )
    return detail, variant


@router.get("/chunks/{chunk_id}")
def read_chunk(
    chunk_id: UUID, variant_id: str | None = None, include_vector: bool = False
) -> ChunkDetail:
    with session_scope() as session:
        detail, variant = chunk_detail(
            session, str(chunk_id), variant_id, include_vector
        )
    detail.chroma = chroma_block(
        variant, detail.chunk_id
    )  # outside the session: a network call
    return detail
