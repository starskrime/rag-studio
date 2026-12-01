from typing import Annotated, Literal

import numpy as np
from chromadb.errors import NotFoundError
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.errors import ApiError
from app.ingestion.index import StoredVectors
from app.models import Chunk, DocumentVersion, PipelineRun, SearchRepresentationRow
from app.retrieval.projection import PROJECTION_LABEL, project_2d
from app.retrieval.search import VectorFilters, resolve_variant, typed_where
from app.vector_store import chroma_store, collection_info

router = APIRouter(tags=["vectors"])


class ListQuery(VectorFilters):
    variant_id: str | None = None
    limit: int = Field(50, ge=1)
    offset: int = Field(0, ge=0)


class VariantBlock(BaseModel):
    id: str
    status: str
    collection_name: str
    embedding_model: str
    dimensions: int
    distance_metric: str
    record_count: int
    configuration: dict


class VectorItem(BaseModel):
    id: str
    chunk_id: str
    document: str
    metadata: dict
    dimensions: int
    chunk_url: str


class VectorPage(BaseModel):
    variant: VariantBlock | None
    items: list[VectorItem]
    total: int | None
    has_more: bool
    limit: int
    offset: int


class Lineage(BaseModel):
    index_variant_id: str
    ingestion_snapshot_id: str
    run_id: str
    document_id: str
    document_version_id: str
    representation_type: str
    embedding_model: str
    search_text_prompt_version_id: str | None
    chunk_strategy: str
    chunk_params: dict


class ProjectionPoint(BaseModel):
    id: str
    chunk_id: str
    x: float
    y: float
    modality: str
    document_id: str


class Projection(BaseModel):
    method: Literal["pca"] = "pca"
    components: int = 2
    label: str = PROJECTION_LABEL
    n_points: int
    truncated: bool
    explained_variance_ratio: list[float]
    note: str | None
    points: list[ProjectionPoint]


class VectorRecord(VectorItem):
    vector: list[float]
    vector_norm: float
    lineage: Lineage


def live_store(variant):
    """The variant's Chroma store with its live count and configuration. Checked first because opening a store
    would silently create a collection a failed variant never got."""
    try:
        info = collection_info(variant)
    except NotFoundError as exc:
        raise ApiError(
            "collection_not_found", "The variant's collection is gone.", 404
        ) from exc
    return chroma_store(variant, StoredVectors({})), info


@router.get("/knowledge-bases/{kb_id}/vectors")
def list_vectors(kb_id: str, query: Annotated[ListQuery, Query()]) -> VectorPage:
    ceiling = get_settings().vector_list_max_limit
    if query.limit > ceiling:
        raise ApiError(
            "validation_error", f"limit is at most {ceiling}.", 422, {"max": ceiling}
        )
    with session_scope() as session:
        variant = resolve_variant(session, kb_id, query.variant_id)
        if variant is None:
            return VectorPage(
                variant=None, items=[], total=0, has_more=False,
                limit=query.limit, offset=query.offset,
            )  # fmt: skip
        where = typed_where(session, kb_id, variant.id, query)
    store, (count, configuration) = live_store(variant)
    got = store.get(
        where=where,
        limit=query.limit + 1,
        offset=query.offset,
        include=["documents", "metadatas"],
    )
    items = [
        VectorItem(
            id=i, chunk_id=i, document=d, metadata=m,
            dimensions=variant.embedding_dimensions, chunk_url=f"/chunks/{i}",
        )
        for i, d, m in zip(
            got["ids"][: query.limit],
            got["documents"],
            got["metadatas"],
            strict=False,
        )
    ]  # fmt: skip
    return VectorPage(
        variant=VariantBlock(
            id=variant.id, status=variant.status, collection_name=variant.collection_name,
            embedding_model=variant.embedding_model, dimensions=variant.embedding_dimensions,
            distance_metric=variant.distance_metric, record_count=count, configuration=configuration,
        ),
        items=items,
        total=None if query.model_fields_set & set(VectorFilters.model_fields) else count,
        has_more=len(got["ids"]) > query.limit,
        limit=query.limit,
        offset=query.offset,
    )  # fmt: skip


@router.get("/knowledge-bases/{kb_id}/vectors/projection")
def project_vectors(
    kb_id: str, variant_id: str | None = None, limit: int = Query(500, ge=1)
) -> Projection:
    """Registered before `{record_id}`, otherwise "projection" would be read as a record id."""
    ceiling = get_settings().projection_max_points
    if limit > ceiling:
        raise ApiError(
            "validation_error", f"limit is at most {ceiling}.", 422, {"max": ceiling}
        )
    with session_scope() as session:
        variant = resolve_variant(session, kb_id, variant_id)
        if variant is None:
            raise ApiError("variant_not_found", "No such index variant.", 404)
        where = typed_where(session, kb_id, variant.id, VectorFilters())
    store, _ = live_store(variant)
    got = store.get(
        where=where, limit=limit + 1, include=["embeddings", "metadatas"]
    )  # the extra record only tells whether the list was cut
    coords, ratio = project_2d(np.asarray(got["embeddings"][:limit]))
    return Projection(
        n_points=len(coords),
        truncated=len(got["ids"]) > limit,
        explained_variance_ratio=ratio,
        note=None
        if ratio[0] > 0
        else "All vectors are identical; the projection has no variance.",
        points=[
            ProjectionPoint(
                id=i, chunk_id=i, x=x, y=y, document_id=m["document_id"],
                modality=next(
                    (k for k in ("table", "formula", "image") if m.get(f"has_{k}")),
                    "text_only",
                ),
            )
            for i, (x, y), m in zip(got["ids"], coords, got["metadatas"], strict=False)
        ],
    )  # fmt: skip


@router.get("/knowledge-bases/{kb_id}/vectors/{record_id}")
def get_vector(
    kb_id: str, record_id: str, variant_id: str | None = None
) -> VectorRecord:
    with session_scope() as session:
        variant = resolve_variant(session, kb_id, variant_id)
        if variant is None:
            raise ApiError("variant_not_found", "No such index variant.", 404)
        where = typed_where(session, kb_id, variant.id, VectorFilters())
        found = session.execute(
            select(
                Chunk, DocumentVersion.document_id, PipelineRun.snapshot_id,
                SearchRepresentationRow,
            )
            .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
            .join(PipelineRun, PipelineRun.id == Chunk.run_id)
            .join(SearchRepresentationRow, SearchRepresentationRow.chunk_id == Chunk.id)
            .where(Chunk.id == record_id)
        ).one_or_none()  # fmt: skip
    store, _ = live_store(variant)
    got = store.get(
        ids=[record_id], where=where, include=["embeddings", "documents", "metadatas"]
    )
    if found is None or not got["ids"]:
        raise ApiError("record_not_found", "No such record in this variant.", 404)
    chunk, document_id, snapshot_id, rep = found
    vector = got["embeddings"][0]
    return VectorRecord(
        id=record_id, chunk_id=record_id, document=got["documents"][0],
        metadata=got["metadatas"][0], dimensions=variant.embedding_dimensions,
        chunk_url=f"/chunks/{record_id}", vector=vector.tolist(),
        vector_norm=float(np.linalg.norm(vector)),
        lineage=Lineage(
            index_variant_id=variant.id, ingestion_snapshot_id=snapshot_id,
            run_id=chunk.run_id, document_id=document_id,
            document_version_id=chunk.document_version_id,
            representation_type=rep.representation_type,
            embedding_model=variant.embedding_model,
            search_text_prompt_version_id=rep.prompt_version_id,
            chunk_strategy=chunk.strategy, chunk_params=chunk.params,
        ),
    )  # fmt: skip
