import logging
from datetime import UTC, datetime
from functools import lru_cache

import chromadb
import httpx
from chromadb.errors import ChromaError, NotFoundError
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.models import (
    Conversation,
    DocumentVersion,
    ExperimentVariant,
    IndexRecord,
    IndexVariant,
    IndexVariantDocument,
    KbChatSelection,
    PipelineRun,
    VectorCleanupTask,
)

logger = logging.getLogger(__name__)


@lru_cache
def chroma_client() -> chromadb.ClientAPI:
    """The shared HTTP client. Chroma connects eagerly and raises ValueError when unreachable, a live client raises
    httpx.ConnectError; converting here gives every caller one transport error type."""
    settings = get_settings()
    try:
        return chromadb.HttpClient(
            host=settings.chroma_host,
            port=settings.chroma_port,
            database=settings.chroma_database,
        )
    except ValueError as exc:
        raise httpx.ConnectError(str(exc)) from exc


def chroma_store(variant: IndexVariant, embedding: Embeddings) -> Chroma:
    """The variant's collection (created on first use, cosine or as configured). The index stage passes
    StoredVectors so it never calls the provider."""
    return Chroma(
        client=chroma_client(),
        collection_name=variant.collection_name,
        embedding_function=embedding,
        collection_configuration={
            "hnsw": {
                "space": variant.distance_metric,
                **variant.embedding_params["hnsw"],
            }
        },
    )


def collection_info(variant: IndexVariant) -> tuple[int, dict]:
    """The live Chroma count and configuration of the variant's collection; NotFoundError when it is gone."""
    collection = chroma_client().get_collection(variant.collection_name)
    return collection.count(), dict(collection.configuration)


def live_store(variant):
    """The variant's Chroma store with its live count and configuration. Checked first because opening a store
    would silently create a collection a failed variant never got."""
    from app.ingestion.index import StoredVectors  # index imports this module

    try:
        info = collection_info(variant)
    except NotFoundError as exc:
        raise ApiError(
            "collection_not_found", "The variant's collection is gone.", 404
        ) from exc
    return chroma_store(variant, StoredVectors({})), info


def variant_references(variant_id: str) -> dict:
    """What depends on a variant: informational in T11 (the purge acknowledgement covers it)."""
    with session_scope() as s:
        return {
            "chat_selection": s.scalar(
                select(KbChatSelection.knowledge_base_id).where(
                    KbChatSelection.index_variant_id == variant_id
                )
            )
            is not None,
            "derived_variants": s.scalar(
                select(func.count()).where(
                    IndexVariant.base_variant_id == variant_id,
                    IndexVariant.status != "purged",
                )
            ),
            "conversations": s.scalar(
                select(func.count()).where(Conversation.index_variant_id == variant_id)
            ),
            "experiments": s.scalar(
                select(
                    func.count(func.distinct(ExperimentVariant.experiment_id))
                ).where(ExperimentVariant.index_variant_id == variant_id)
            ),
        }


def _require_purgeable(variant: IndexVariant) -> None:
    if variant.status not in ("ready", "failed"):
        raise ApiError(
            "variant_not_purgeable",
            f"A {variant.status} variant cannot be purged.",
            409,
        )


def purge_variant(variant_id: str, ack: bool, name: str) -> None:
    """Drop the variant's collection, keep its rows and lineage. Deleting the collection first makes a crash
    before the SQLite write repairable by purging again."""
    with session_scope() as s:
        variant = s.get(IndexVariant, variant_id)
        if variant is None:
            raise ApiError("variant_not_found", "No such index variant.", 404)
        _require_purgeable(variant)
        if ack is not True:
            raise ApiError(
                "acknowledgement_required", "Purging must be acknowledged.", 422
            )
        if name != variant.collection_name:
            raise ApiError("name_mismatch", "Type the collection name to confirm.", 422)
        collection_name = variant.collection_name
    try:
        chroma_client().delete_collection(collection_name)
    except NotFoundError:
        pass

    def mark(s: Session) -> None:
        # The status may have changed since the first check (a retry revived the variant).
        _require_purgeable(s.get(IndexVariant, variant_id))
        # Vectors stay for runs another live variant still uses (carry-forward shares them).
        mine = select(IndexVariantDocument.run_id).where(
            IndexVariantDocument.variant_id == variant_id
        )
        shared = (
            select(IndexVariantDocument.run_id)
            .join(IndexVariant, IndexVariant.id == IndexVariantDocument.variant_id)
            .where(IndexVariant.id != variant_id, IndexVariant.status != "purged")
        )
        s.execute(
            update(IndexRecord)
            .where(IndexRecord.run_id.in_(mine), IndexRecord.run_id.not_in(shared))
            .values(vector=None)
        )
        s.execute(
            delete(KbChatSelection).where(
                KbChatSelection.index_variant_id == variant_id
            )
        )
        s.execute(
            update(IndexVariant)
            .where(IndexVariant.id == variant_id)
            .values(status="purged", purged_at=datetime.now(UTC))
        )

    write_with_retry(mark)


def reconcile_collections() -> None:
    """Delete `idx_*` collections without a variant row and fail building variants whose run ended. Chroma is
    listed before SQLite is read: a variant row is inserted before its collection, so a listed collection
    always has its row."""
    listed = [c.name for c in chroma_client().list_collections()]
    with session_scope() as s:
        known = set(s.scalars(select(IndexVariant.collection_name)))
        ready = s.scalars(
            select(IndexVariant.collection_name).where(IndexVariant.status == "ready")
        ).all()
    for name in listed:
        if name.startswith("idx_") and name not in known:
            logger.warning("deleting orphan collection %s", name)
            chroma_client().delete_collection(name)
    for name in set(ready) - set(listed):
        logger.warning("ready variant has no collection: %s", name)

    def fail_dead_builds(s: Session) -> None:
        # The collection is kept: Retry resumes into it.
        s.execute(
            update(IndexVariant)
            .where(
                IndexVariant.status == "building",
                IndexVariant.created_by_run_id.is_(None)
                | IndexVariant.created_by_run_id.in_(
                    select(PipelineRun.id).where(
                        PipelineRun.status.in_(("failed", "cancelled"))
                    )
                ),
            )
            .values(status="failed")
        )

    write_with_retry(fail_dead_builds)


def queue_document_cleanup(session: Session, document_id: str) -> None:
    """Inside the document-delete transaction: queue a Chroma delete per variant that holds the document."""
    members = session.scalars(
        select(IndexVariantDocument)
        .join(
            DocumentVersion,
            DocumentVersion.id == IndexVariantDocument.document_version_id,
        )
        .where(
            DocumentVersion.document_id == document_id,
            IndexVariantDocument.removed_at.is_(None),
        )
    ).all()
    now = datetime.now(UTC)
    for member in members:
        variant = session.get(IndexVariant, member.variant_id)
        if variant.status == "purged":
            continue
        member.removed_at = now
        session.add(
            VectorCleanupTask(
                collection_name=variant.collection_name,
                where_json={"document_id": document_id},
                status="pending",
                attempts=0,
                created_at=now,
                updated_at=now,
            )
        )


def drain_cleanup() -> None:
    """Run pending Chroma deletes. A transport error keeps the task pending for the next pass; other Chroma
    errors fail it; a missing collection means nothing is left to delete."""
    with session_scope() as s:
        pending = [
            (t.id, t.collection_name, t.where_json)
            for t in s.scalars(
                select(VectorCleanupTask).where(VectorCleanupTask.status == "pending")
            )
        ]
    for task_id, collection_name, where in pending:
        status, error = "done", None
        try:
            chroma_client().get_collection(collection_name).delete(where=where)
        except NotFoundError:
            pass
        except httpx.TransportError as exc:
            status, error = "pending", str(exc)
        except ChromaError as exc:
            status, error = "failed", str(exc)
        write_with_retry(
            lambda s, task_id=task_id, status=status, error=error: s.execute(
                update(VectorCleanupTask)
                .where(VectorCleanupTask.id == task_id)
                .values(
                    status=status,
                    last_error=error,
                    attempts=VectorCleanupTask.attempts + 1,
                    updated_at=datetime.now(UTC),
                )
            )
        )
