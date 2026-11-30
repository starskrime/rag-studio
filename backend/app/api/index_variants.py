from datetime import UTC, datetime
from typing import Annotated, Literal

from chromadb.errors import NotFoundError
from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.knowledge_bases import get_kb_or_404
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.models import (
    IndexRecord,
    IndexVariant,
    IndexVariantDocument,
    KbChatSelection,
)
from app.vector_store import chroma_client, purge_variant, variant_references

router = APIRouter(tags=["index-variants"])


class VariantItem(BaseModel):
    id: str
    revision: int
    status: str
    diagnostic: bool
    embedding_model: str
    embedding_dimensions: int
    distance_metric: str
    record_count: int
    usage: dict | None
    created_at: datetime
    published_at: datetime | None
    is_chat_selected: bool


class VariantDetail(VariantItem):
    knowledge_base_id: str
    collection_name: str
    source_manifest: list
    source_manifest_hash: str
    ingestion_snapshot_id: str
    run_id: str | None
    base_variant_id: str | None
    embedding_params: dict
    validation_report: dict | None
    chroma_count: int | None
    configuration: dict | None
    references: dict


class VariantPage(BaseModel):
    items: list[VariantItem]
    total: int
    limit: int
    offset: int


class ChatVariantIn(BaseModel):
    index_variant_id: str


class ChatVariantOut(ChatVariantIn):
    selected_by: str


class PurgeIn(BaseModel):
    acknowledge_reproducibility_loss: bool = False
    confirm_collection_name: str = ""


def _items(session: Session, variants: list[IndexVariant]) -> list[VariantItem]:
    """Items with record counts (indexed records of the variant's non-removed documents) in one grouped query."""
    ids = [v.id for v in variants]
    counts = dict(
        session.execute(
            select(IndexVariantDocument.variant_id, func.count())
            .join(IndexRecord, IndexRecord.run_id == IndexVariantDocument.run_id)
            .where(
                IndexVariantDocument.variant_id.in_(ids),
                IndexVariantDocument.removed_at.is_(None),
                IndexRecord.status == "indexed",
            )
            .group_by(IndexVariantDocument.variant_id)
        ).all()
    )
    selected = {
        s.index_variant_id
        for s in session.scalars(
            select(KbChatSelection).where(KbChatSelection.index_variant_id.in_(ids))
        )
    }
    return [
        VariantItem(
            **{k: getattr(v, k) for k in VariantItem.model_fields if hasattr(v, k)},
            record_count=counts.get(v.id, 0),
            is_chat_selected=v.id in selected,
        )
        for v in variants
    ]


def _detail(variant_id: str) -> VariantDetail:
    with session_scope() as session:
        v = session.get(IndexVariant, variant_id)
        if v is None:
            raise ApiError("variant_not_found", "No such index variant.", 404)
        item = _items(session, [v])[0]
        fields = {
            k: getattr(v, k)
            for k in VariantDetail.model_fields
            if k not in VariantItem.model_fields and hasattr(v, k)
        }
        fields["run_id"] = v.created_by_run_id
        live = v.status in ("ready", "building")
        name = v.collection_name
    count = configuration = None
    if live:
        try:
            collection = chroma_client().get_collection(name)
            count, configuration = collection.count(), dict(collection.configuration)
        except NotFoundError:
            pass
    return VariantDetail(
        **item.model_dump(),
        **fields,
        chroma_count=count,
        configuration=configuration,
        references=variant_references(variant_id),
    )


@router.get("/knowledge-bases/{kb_id}/index-variants")
def list_index_variants(
    kb_id: str,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Literal["building", "ready", "failed", "purged"] | None = None,
) -> VariantPage:
    where = [IndexVariant.knowledge_base_id == kb_id] + (
        [IndexVariant.status == status] if status else []
    )
    with session_scope() as session:
        get_kb_or_404(session, kb_id)
        total = session.scalar(
            select(func.count()).select_from(IndexVariant).where(*where)
        )
        found = session.scalars(
            select(IndexVariant)
            .where(*where)
            .order_by(IndexVariant.revision.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        items = _items(session, list(found))
    return VariantPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/index-variants/{variant_id}")
def get_index_variant(variant_id: str) -> VariantDetail:
    return _detail(variant_id)


@router.put("/knowledge-bases/{kb_id}/chat-variant")
def select_chat_variant(kb_id: str, body: ChatVariantIn) -> ChatVariantOut:
    def select_variant(session: Session) -> None:
        get_kb_or_404(session, kb_id)
        v = session.get(IndexVariant, body.index_variant_id)
        if v is None or v.knowledge_base_id != kb_id:
            raise ApiError("variant_not_found", "No such index variant.", 404)
        if v.status != "ready":
            raise ApiError(
                "variant_not_ready", f"A {v.status} variant cannot be selected.", 409
            )
        if v.diagnostic:
            raise ApiError(
                "diagnostic_variant", "A diagnostic variant cannot serve chat.", 409
            )
        selection = session.get(KbChatSelection, kb_id)
        if selection is None:
            selection = KbChatSelection(knowledge_base_id=kb_id)
            session.add(selection)
        selection.index_variant_id = v.id
        selection.selected_by = "user"
        selection.updated_at = datetime.now(UTC)

    write_with_retry(select_variant)
    return ChatVariantOut(index_variant_id=body.index_variant_id, selected_by="user")


@router.post("/index-variants/{variant_id}/purge")
def purge_index_variant(variant_id: str, body: PurgeIn) -> VariantDetail:
    purge_variant(
        variant_id, body.acknowledge_reproducibility_loss, body.confirm_collection_name
    )
    return _detail(variant_id)
