"""The `index` and `validate` stages against a real Chroma: one isolated, validated collection per variant. Fake embedders only."""

import contextlib
import uuid

import chromadb
import httpx
import pytest
from chromadb.errors import NotFoundError
from sqlalchemy import select, update

from app.config import get_settings
from app.db import session_scope
from app.ingestion import index, pipeline
from app.models import IndexRecord, IndexVariant, KbChatSelection, StageExecution
from app.vector_store import chroma_client, chroma_store
from tests.integration import test_prepare_embed_stages as prepared
from tests.integration.test_prepare_embed_stages import (
    seed_run,
    stage_of,
    text_chunk,
    with_embedding,
)

embedder = prepared.embedder  # the counting fake embedder fixture

FOUR = {
    "prepare_documents": index.prepare_documents_stage,
    "embed": index.embed_stage,
    "index": index.index_stage,
    "validate": index.validate_stage,
}


@pytest.fixture(autouse=True)
def drop_collections():
    """Delete every collection a test's variants created, through the raw client."""
    yield
    with session_scope() as s:
        names = list(s.scalars(select(IndexVariant.collection_name)))
    for name in names:
        with contextlib.suppress(NotFoundError):
            chroma_client().delete_collection(name)


def chunks(n=5):
    return [text_chunk(f"chunk number {i}") for i in range(n)]


def variants() -> list[IndexVariant]:
    with session_scope() as s:
        return list(s.scalars(select(IndexVariant).order_by(IndexVariant.revision)))


def count(variant) -> int:
    return chroma_client().get_collection(variant.collection_name).count()


def test_full_four_stage_flow_publishes(env, embedder, monkeypatch):
    """AC5/AC7: four stages publish a ready variant, auto-select it, and Chroma holds one record per indexed chunk."""
    run_id = seed_run(env, chunks(), monkeypatch, stages=FOUR)
    (variant,) = variants()
    assert variant.status == "ready" and variant.published_at
    with session_scope() as s:
        selection = s.get(KbChatSelection, "kb")
        records = s.scalar(
            select(IndexRecord.run_id).where(IndexRecord.run_id == run_id).limit(1)
        )
    assert (selection.index_variant_id, selection.selected_by) == (variant.id, "auto")
    assert records == run_id and count(variant) == 5
    assert stage_of(run_id, "index").counts == {"upserted": 5}
    assert stage_of(run_id, "validate").counts["ids_ok"] is True


def test_collection_is_cosine_ids_documents_metadata_match_records(
    env, embedder, monkeypatch
):
    """AC5: cosine read back from the server; ids, documents and metadata equal the stored records plus the variant keys."""
    run_id = seed_run(env, chunks(), monkeypatch, stages=FOUR)
    (variant,) = variants()
    config = chroma_client().get_collection(variant.collection_name).configuration
    assert config["hnsw"]["space"] == "cosine"
    got = chroma_store(variant, index.StoredVectors({})).get(
        include=["documents", "metadatas"]
    )
    with session_scope() as s:
        docs = {
            r.chunk_id: r.document_json
            for r in s.scalars(select(IndexRecord).where(IndexRecord.run_id == run_id))
        }
    assert sorted(got["ids"]) == sorted(docs)
    for id_, text, meta in zip(
        got["ids"], got["documents"], got["metadatas"], strict=True
    ):
        assert text == docs[id_]["page_content"]
        assert meta == {
            **docs[id_]["metadata"],
            "index_variant_id": variant.id,
            "index_version": "v1",
        }


def test_retry_after_embed_makes_zero_embedding_calls_and_count_stays(
    env, embedder, monkeypatch
):
    """AC4: a failure in index after embed is retried without embedding again and without duplicating records."""
    real = index.chroma_store
    monkeypatch.setattr(
        index, "chroma_store", lambda *a: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    run_id = seed_run(env, chunks(), monkeypatch, stages=FOUR)
    assert stage_of(run_id, "index").status == "failed"
    calls = len(embedder.batches)
    monkeypatch.setattr(index, "chroma_store", real)
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    (variant,) = variants()
    assert len(embedder.batches) == calls and variant.created_by_run_id == run_id
    assert variant.status == "ready" and count(variant) == 5


def test_validate_fails_on_dropped_record_and_foreign_kb(env, embedder, monkeypatch):
    """AC6: a dropped id and a foreign knowledge_base_id fail validate; the variant is never ready and nothing is selected."""

    def index_then_tamper(ctx):
        result = index.index_stage(ctx)
        (variant,) = variants()
        collection = chroma_client().get_collection(variant.collection_name)
        ids = collection.get()["ids"]
        collection.delete(ids=[ids[0]])
        collection.update(ids=[ids[1]], metadatas=[{"knowledge_base_id": "other"}])
        tamper.extend(ids[:2])
        return result

    tamper: list[str] = []
    seed_run(
        env,
        chunks(),
        monkeypatch,
        stages={**FOUR, "index": index_then_tamper},
    )
    (variant,) = variants()
    assert variant.status == "failed"
    text = " ".join(variant.validation_report["problems"])
    assert tamper[0] in text and tamper[1] in text
    with session_scope() as s:
        assert s.get(KbChatSelection, "kb") is None


def test_validate_fails_on_wrong_dimension_vector(env, embedder, monkeypatch):
    """AC6: vectors whose dimension differs from the variant's (Chroma itself refuses to mix them) fail validate by name."""

    def index_then_change_dimension(ctx):
        result = index.index_stage(ctx)
        with session_scope(write=True) as s:
            s.execute(update(IndexVariant).values(embedding_dimensions=16))
        return result

    seed_run(
        env,
        chunks(),
        monkeypatch,
        stages={**FOUR, "index": index_then_change_dimension},
    )
    (variant,) = variants()
    assert variant.status == "failed"
    assert "wrong vector dimension" in " ".join(variant.validation_report["problems"])


def test_building_variant_is_never_chat_eligible(env, embedder, monkeypatch):
    """AC7: between index and validate the variant is building and no selection row exists."""
    seed_run(
        env, chunks(), monkeypatch, stages={k: v for k, v in FOUR.items() if k != "validate"}
    )  # fmt: skip
    (variant,) = variants()
    assert variant.status == "building"
    with session_scope() as s:
        assert s.get(KbChatSelection, "kb") is None


def test_second_variant_with_other_dimensions_leaves_first_untouched(
    env, embedder, monkeypatch
):
    """AC8: reprocessing with another dimension builds a second collection and leaves the first byte-identical."""
    cfg_a = with_embedding(env, dimensions=64)
    cfg_b = with_embedding(cfg_a, dimensions=32)
    embedder.dim = 64
    seed_run(
        env, chunks(), monkeypatch, stages=FOUR, config=cfg_a
    )  # fmt: skip
    (first,) = variants()
    collection = chroma_client().get_collection(first.collection_name)
    before = collection.get(include=["embeddings", "documents", "metadatas"])
    embedder.dim = 32
    seed_run(
        env, chunks(), monkeypatch, stages=FOUR, key="k2", version="v1",
        config=cfg_b,
    )  # fmt: skip
    first, second = variants()
    assert first.collection_name != second.collection_name
    after = collection.get(include=["embeddings", "documents", "metadatas"])
    assert (before["ids"], before["documents"], before["metadatas"]) == (
        after["ids"], after["documents"], after["metadatas"],
    )  # fmt: skip
    assert (before["embeddings"] == after["embeddings"]).all()
    assert (first.embedding_dimensions, second.embedding_dimensions) == (64, 32)
    assert count(first) == count(second) == 5 and second.status == "ready"


def test_metadata_filter_on_knowledge_base_id(env, embedder, monkeypatch):
    """Metadata filters work on the stored keys: the owning KB matches everything, another matches nothing."""
    seed_run(env, chunks(), monkeypatch, stages=FOUR)
    (variant,) = variants()
    store = chroma_store(variant, index.StoredVectors({}))
    assert len(store.get(where={"knowledge_base_id": "kb"})["ids"]) == 5
    assert store.get(where={"knowledge_base_id": "nope"})["ids"] == []


def test_existing_collection_with_other_space_fails(env, embedder, monkeypatch):
    """A leftover collection with another distance space fails the stage and receives nothing."""
    fixed = uuid.uuid4()
    monkeypatch.setattr(index, "uuid4", lambda: fixed)
    name = f"idx_{fixed}"
    collection = chroma_client().create_collection(
        name, configuration={"hnsw": {"space": "l2"}}
    )
    run_id = seed_run(env, chunks(), monkeypatch, stages=FOUR)
    stage = stage_of(run_id, "index")
    assert stage.status == "failed" and "space" in stage.error["message"]
    assert collection.count() == 0


def test_existing_collection_with_other_dimension_fails(env, embedder, monkeypatch):
    """A leftover collection holding vectors of another dimension fails the stage and receives nothing."""
    fixed = uuid.uuid4()
    monkeypatch.setattr(index, "uuid4", lambda: fixed)
    collection = chroma_client().create_collection(
        f"idx_{fixed}", configuration={"hnsw": {"space": "cosine"}}
    )
    collection.add(ids=["old"], embeddings=[[1.0, 2.0, 3.0]])
    run_id = seed_run(env, chunks(), monkeypatch, stages=FOUR)
    stage = stage_of(run_id, "index")
    assert stage.status == "failed" and "3-dimensional" in stage.error["message"]
    assert collection.count() == 1


def test_chroma_count_matches_record_count_with_a_fresh_client(
    env, embedder, monkeypatch
):
    """AC13: a brand-new HTTP client sees exactly the indexed record count."""
    seed_run(env, chunks(7), monkeypatch, stages=FOUR)
    (variant,) = variants()
    settings = get_settings()
    fresh = chromadb.HttpClient(
        host=settings.chroma_host,
        port=settings.chroma_port,
        database=settings.chroma_database,
    )
    with session_scope() as s:
        indexed = len(
            list(s.scalars(select(IndexRecord).where(IndexRecord.status == "indexed")))
        )
    assert fresh.get_collection(variant.collection_name).count() == indexed == 7


def test_unreachable_chroma_is_transient(env, embedder, monkeypatch):
    """A refused connection to Chroma makes the index stage retry instead of fail outright."""

    def refuse():
        raise httpx.ConnectError("down")

    monkeypatch.setattr(index, "chroma_client", refuse)
    run_id = seed_run(env, chunks(), monkeypatch, stages=FOUR)
    with session_scope() as s:
        statuses = list(
            s.scalars(
                select(StageExecution.status).where(
                    StageExecution.run_id == run_id, StageExecution.stage == "index"
                )
            )
        )
    assert "retrying" in statuses
