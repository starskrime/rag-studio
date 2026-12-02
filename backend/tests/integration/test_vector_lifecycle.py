"""Variant lifecycle against a real Chroma and file-backed SQLite: references, purge, reconciliation and document-delete cleanup. Fake embedders only."""

import logging
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import vector_store, worker
from app.config import get_settings
from app.db import session_scope
from app.errors import ApiError
from app.main import app
from app.models import (
    IndexRecord,
    IndexVariant,
    IndexVariantDocument,
    KbChatSelection,
    PipelineRun,
    VectorCleanupTask,
)
from app.vector_store import (
    chroma_client,
    drain_cleanup,
    purge_variant,
    reconcile_collections,
    variant_references,
)
from tests.integration import test_prepare_embed_stages as prepared
from tests.integration.test_index_carry_forward import publish
from tests.integration.test_index_stages import drop_collections, variants  # noqa: F401
from tests.integration.test_prepare_embed_stages import with_embedding

embedder = prepared.embedder  # the counting fake embedder fixture

DOC0 = str(uuid.UUID(int=0))


def names() -> set[str]:
    return {c.name for c in chroma_client().list_collections()}


def row(variant_id):
    with session_scope() as s:
        return s.get(IndexVariant, variant_id)


def chroma_at(monkeypatch, port: int) -> None:
    """Point the shared client at `port` (a dead one makes every Chroma call fail with a transport error)."""
    monkeypatch.setenv("CHROMA_PORT", str(port))
    get_settings.cache_clear()
    chroma_client.cache_clear()


def test_reconcile_deletes_orphan_fails_cancelled_building_keeps_ready(
    env, embedder, monkeypatch, caplog
):
    """AC10: an orphan idx_ collection is deleted and logged, a cancelled building variant fails with its collection kept, ready and retrying ones and foreign collections are untouched."""
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    embedder.dim = 32
    cfg32 = with_embedding(env, dimensions=32)
    publish(env, monkeypatch, 2, config=cfg32)
    embedder.dim = 48
    publish(env, monkeypatch, 3, config=with_embedding(cfg32, dimensions=48))
    a, b, c, d = variants()
    with session_scope(write=True) as s:
        for v, status in ((b, "cancelled"), (c, "retrying")):
            s.execute(
                update(IndexVariant)
                .where(IndexVariant.id == v.id)
                .values(status="building")
            )
            s.execute(
                update(PipelineRun)
                .where(PipelineRun.id == v.created_by_run_id)
                .values(status=status)
            )
    chroma_client().delete_collection(d.collection_name)
    orphan, foreign = f"idx_{uuid.uuid4()}", f"other_{uuid.uuid4().hex}"
    chroma_client().create_collection(orphan)
    chroma_client().create_collection(foreign)
    with caplog.at_level(logging.INFO):
        reconcile_collections()
    try:
        assert orphan not in names() and orphan in caplog.text
        assert foreign in names() and b.collection_name in names()
        assert [row(v.id).status for v in (a, b, c, d)] == [
            "ready",
            "failed",
            "building",
            "ready",
        ]
    finally:
        chroma_client().delete_collection(foreign)


def test_reconcile_never_deletes_a_collection_whose_row_is_being_created(
    env, embedder, monkeypatch
):
    """The row exists before its collection does, so a building variant of a running run keeps its collection."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    with session_scope(write=True) as s:
        s.execute(
            update(IndexVariant)
            .where(IndexVariant.id == a.id)
            .values(status="building")
        )
        s.execute(
            update(PipelineRun)
            .where(PipelineRun.id == a.created_by_run_id)
            .values(status="running")
        )
    reconcile_collections()
    assert a.collection_name in names() and row(a.id).status == "building"


def test_purge_with_name_deletes_collection_keeps_rows_clears_selection(
    env, embedder, monkeypatch
):
    """AC11: purge drops the collection, keeps rows, nulls only vectors no other variant uses, clears the selection and cannot repeat."""
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    a, b = variants()
    purge_variant(b.id, True, b.collection_name)
    assert b.collection_name not in names() and a.collection_name in names()
    got = row(b.id)
    assert got.status == "purged" and got.purged_at
    with session_scope() as s:
        vectors = {
            r.run_id: r.vector is not None
            for r in s.scalars(select(IndexRecord).where(IndexRecord.run_id.in_(
                select(IndexVariantDocument.run_id).where(IndexVariantDocument.variant_id == b.id))))
        }  # fmt: skip
        assert s.get(KbChatSelection, "kb") is None
        assert s.scalars(
            select(IndexVariantDocument).where(IndexVariantDocument.variant_id == b.id)
        ).all()
    assert vectors == {a.created_by_run_id: True, b.created_by_run_id: False}
    with pytest.raises(ApiError) as exc:
        purge_variant(b.id, True, b.collection_name)
    assert (exc.value.status_code, exc.value.code) == (409, "variant_not_purgeable")


def test_purge_without_ack_or_with_wrong_name_changes_nothing(
    env, embedder, monkeypatch
):
    """AC11: a missing acknowledgement or a wrong collection name is a 422 and nothing is deleted."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    for ack, name, code in (
        (False, a.collection_name, "acknowledgement_required"),
        (True, "idx_other", "name_mismatch"),
    ):
        with pytest.raises(ApiError) as exc:
            purge_variant(a.id, ack, name)
        assert (exc.value.status_code, exc.value.code) == (422, code)
    assert a.collection_name in names() and row(a.id).status == "ready"


def test_purge_when_collection_already_missing_still_completes(
    env, embedder, monkeypatch
):
    """A crash between deleting the collection and the SQLite write is repaired by purging again."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    chroma_client().delete_collection(a.collection_name)
    purge_variant(a.id, True, a.collection_name)
    assert row(a.id).status == "purged"


def test_variant_references_reports_selection_and_derived(env, embedder, monkeypatch):
    """The references report whether chat selects the variant and how many non-purged variants derive from it."""
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    a, b = variants()
    assert variant_references(a.id) == {
        "chat_selection": False,
        "derived_variants": 1,
        "conversations": 0,
        "experiments": 0,
    }
    assert variant_references(b.id) == {
        "chat_selection": True,
        "derived_variants": 0,
        "conversations": 0,
        "experiments": 0,
    }
    purge_variant(b.id, True, b.collection_name)
    assert variant_references(a.id)["derived_variants"] == 0


def test_document_delete_cleans_both_variants_and_retries_while_chroma_down(
    env, embedder, monkeypatch
):
    """AC12: deleting a document queues one cleanup per variant holding it, survives a Chroma outage with attempts recorded, then removes only that document's vectors."""
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    a, b = variants()
    live_port = get_settings().chroma_port
    chroma_at(monkeypatch, 1)
    try:
        assert TestClient(app).delete(f"/api/v1/documents/{DOC0}").status_code == 204
        with session_scope() as s:
            tasks = s.scalars(select(VectorCleanupTask)).all()
            removed = s.scalars(
                select(IndexVariantDocument).where(
                    IndexVariantDocument.document_version_id == "v0"
                )
            ).all()
            assert {t.collection_name for t in tasks} == {
                a.collection_name,
                b.collection_name,
            }
            assert [t.status for t in tasks] == ["pending", "pending"]
            assert len(removed) == 2 and all(r.removed_at for r in removed)
        for attempts in (1, 2):
            drain_cleanup()
            with session_scope() as s:
                got = s.scalars(select(VectorCleanupTask)).all()
            assert {(t.status, t.attempts) for t in got} == {("pending", attempts)}
            assert all(t.last_error for t in got)
    finally:
        chroma_at(monkeypatch, live_port)
    drain_cleanup()
    with session_scope() as s:
        assert {t.status for t in s.scalars(select(VectorCleanupTask))} == {"done"}
    for v, left in ((a, 0), (b, 3)):
        docs = (
            chroma_client().get_collection(v.collection_name).get(include=["metadatas"])
        )
        assert len(docs["ids"]) == left
        assert DOC0 not in {m["document_id"] for m in docs["metadatas"]}


def test_cleanup_for_a_collection_that_no_longer_exists_is_done(env):
    """A cleanup task whose collection is gone has nothing to delete and completes."""
    now = datetime.now(UTC)
    with session_scope(write=True) as s:
        s.add(
            VectorCleanupTask(
                collection_name=f"idx_{uuid.uuid4()}", where_json={"document_id": "x"},
                status="pending", attempts=0, created_at=now, updated_at=now,
            )
        )  # fmt: skip
    drain_cleanup()
    with session_scope() as s:
        assert s.scalar(select(VectorCleanupTask.status)) == "done"


def test_worker_ready_handler_runs_reconciliation(env):
    """M1: the worker_ready handler deletes an orphan idx_ collection."""
    orphan = f"idx_{uuid.uuid4()}"
    chroma_client().create_collection(orphan)
    worker._reconcile_collections()
    assert orphan not in names()


def test_purge_rechecks_status_inside_its_write(env, embedder, monkeypatch):
    """I2: a variant that turns building after the first check is not marked purged; the purge answers 409."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    real = chroma_client()

    class RacingClient:
        def delete_collection(self, name):
            with session_scope(write=True) as s:
                s.execute(
                    update(IndexVariant)
                    .where(IndexVariant.id == a.id)
                    .values(status="building")
                )
            real.delete_collection(name)

    monkeypatch.setattr(vector_store, "chroma_client", RacingClient)
    with pytest.raises(ApiError) as exc:
        purge_variant(a.id, True, a.collection_name)
    assert exc.value.status_code == 409 and row(a.id).status == "building"
