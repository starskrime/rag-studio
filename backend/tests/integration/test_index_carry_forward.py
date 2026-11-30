"""Carry-forward, variant_busy, auto-selection and the diagnostic flag of the `index` stage against a real Chroma and file-backed SQLite."""

import json
import threading
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update

from app.canonical import canonical_hash
from app.config import get_settings
from app.db import session_scope
from app.ingestion import index, pipeline
from app.ingestion.pipeline import StageError, TransientStageError
from app.models import (
    DocumentVersion,
    IndexVariant,
    IndexVariantDocument,
    KbChatSelection,
    StageExecution,
)
from app.vector_store import chroma_client, purge_variant
from tests.integration import test_prepare_embed_stages as prepared
from tests.integration.test_index_stages import FOUR, count, drop_collections, variants  # noqa: F401
from tests.integration.test_prepare_embed_stages import (
    seed_run,
    stage_of,
    text_chunk,
    with_embedding,
)

embedder = prepared.embedder  # the counting fake embedder fixture


def doc(n, size=3):
    """Chunks whose text names document n, so embedding calls can be attributed."""
    return [text_chunk(f"doc{n} text {i}") for i in range(size)]


def publish(env, monkeypatch, n, size=3, **kw):
    """Run all four stages for document version v<n>."""
    kw.setdefault("stages", FOUR)
    return seed_run(env, doc(n, size), monkeypatch, key=f"k{n}", version=f"v{n}", **kw)


def snapshot_of(variant):
    got = (
        chroma_client()
        .get_collection(variant.collection_name)
        .get(include=["metadatas"])
    )
    return sorted(
        zip(
            got["ids"],
            (json.dumps(m, sort_keys=True) for m in got["metadatas"]),
            strict=True,
        )
    )


def versions_of(variant) -> set[str]:
    with session_scope() as s:
        return set(
            s.scalars(
                select(IndexVariantDocument.document_version_id).where(
                    IndexVariantDocument.variant_id == variant.id
                )
            )
        )


def selection():
    with session_scope() as s:
        row = s.get(KbChatSelection, "kb")
        return row and (row.index_variant_id, row.selected_by)


def test_second_document_carries_first_with_zero_embedding_calls_and_moves_auto_selection(
    env,
    embedder,
    monkeypatch,
):
    """AC16: document 2 embeds only its own texts, the new variant holds both documents, the old variant is untouched, auto selection moves."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    before, calls = snapshot_of(a), len(embedder.batches)
    publish(env, monkeypatch, 1)
    a2, b = variants()
    sent = [t for batch in embedder.batches[calls:] for t in batch]
    assert sent and all(t.startswith("doc1") for t in sent)
    assert b.base_variant_id == a.id and versions_of(b) == {"v0", "v1"}
    got = chroma_client().get_collection(b.collection_name).get(include=["metadatas"])
    assert len(got["ids"]) == 6
    assert {m["index_variant_id"] for m in got["metadatas"]} == {b.id}
    assert snapshot_of(a2) == before and count(a2) == 3
    assert selection() == (b.id, "auto")
    assert b.source_manifest_hash == canonical_hash(sorted(["0" * 32, "1" * 32]))


def test_user_selection_stays(env, embedder, monkeypatch):
    """AC16: a user-chosen variant stays selected when a newer variant is published."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    with session_scope(write=True) as s:
        s.get(KbChatSelection, "kb").selected_by = "user"
    publish(env, monkeypatch, 1)
    assert selection() == (a.id, "user")


def test_other_version_of_same_document_is_replaced(env, embedder, monkeypatch):
    """A newer version of a document replaces the older version in the carried member list."""
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    with session_scope(write=True) as s:
        s.add(
            DocumentVersion(
                id="v0b", document_id=str(uuid.UUID(int=0)), version_number=2,
                status="uploaded", created_at=datetime.now(UTC),
            )
        )  # fmt: skip
    seed_run(env, doc(5), monkeypatch, key="k3", version="v0b", stages=FOUR)
    c = variants()[-1]
    assert versions_of(c) == {"v1", "v0b"} and count(c) == 6


def test_new_config_makes_unrelated_variant_and_keeps_auto_selection(
    env,
    embedder,
    monkeypatch,
):
    """A different configuration has no base, holds only the reprocessed document and leaves the auto selection on the old variant."""
    publish(env, monkeypatch, 0)
    embedder.dim = 32
    publish(env, monkeypatch, 1, config=with_embedding(env, dimensions=32))
    a, b = variants()
    assert b.base_variant_id is None and versions_of(b) == {"v1"}
    assert selection() == (a.id, "auto")


def test_same_key_runs_serialize_on_variant_busy_and_final_variant_has_both(
    env,
    embedder,
    monkeypatch,
):
    """AC17: two runs of one key from two threads never build two variants at once; the second waits, then carries the first."""
    monkeypatch.setenv("PIPELINE_STAGE_MAX_ATTEMPTS", "200")
    monkeypatch.setenv("PIPELINE_BACKOFF_CAP_S", "0.05")
    get_settings.cache_clear()
    arrived, release = threading.Event(), threading.Event()

    def hold_validate(ctx):
        if not arrived.is_set():  # only the first run holds its variant in `building`
            arrived.set()
            assert release.wait(30)
        return index.validate_stage(ctx)

    def index_then_release_on_busy(ctx):
        try:
            return index.index_stage(ctx)
        except TransientStageError:
            release.set()
            raise

    stages = {**FOUR, "validate": hold_validate, "index": index_then_release_on_busy}
    first = threading.Thread(
        target=publish, args=(env, monkeypatch, 0), kwargs={"stages": stages}
    )
    first.start()
    assert arrived.wait(30)
    second = publish(env, monkeypatch, 1, stages=stages)
    first.join(30)
    a, b = variants()
    assert (a.status, b.status) == ("ready", "ready")
    assert b.base_variant_id == a.id and versions_of(b) == {"v0", "v1"}
    with session_scope() as s:
        statuses = set(
            s.scalars(
                select(StageExecution.status).where(
                    StageExecution.run_id == second, StageExecution.stage == "index"
                )
            )
        )
    assert {"retrying", "completed"} <= statuses
    assert selection() == (b.id, "auto")


def test_exhausted_busy_retries_fail_with_variant_busy_then_retry_succeeds(
    env,
    embedder,
    monkeypatch,
):
    """AC17: with attempts exhausted the run fails naming variant_busy; Retry succeeds once the other variant is no longer building."""
    monkeypatch.setenv("PIPELINE_STAGE_MAX_ATTEMPTS", "1")
    get_settings.cache_clear()
    no_validate = {k: v for k, v in FOUR.items() if k != "validate"}
    publish(env, monkeypatch, 0, stages=no_validate)
    (a,) = variants()
    second = publish(env, monkeypatch, 1)
    assert "variant_busy" in stage_of(second, "index").error["message"]
    assert len(variants()) == 1
    with session_scope(write=True) as s:
        s.execute(
            update(IndexVariant).where(IndexVariant.id == a.id).values(status="failed")
        )
    pipeline.retry_run(second)
    pipeline.run_pipeline_task(second)
    assert variants()[1].status == "ready"


def test_diagnostic_variant_is_flagged_and_never_auto_selected(
    env, embedder, monkeypatch
):
    """AC18: a raw-text diagnostic variant is marked, creates no selection and is not a base for normal variants."""
    publish(env, monkeypatch, 0, diagnostic="raw_text_only")
    (d,) = variants()
    assert d.diagnostic and d.status == "ready" and selection() is None
    publish(env, monkeypatch, 1)
    _, normal = variants()
    assert normal.base_variant_id is None and versions_of(normal) == {"v1"}
    assert selection() == (normal.id, "auto")


def fail_in_index(env, monkeypatch, n=0):
    """A run that fails after its index stage upserted, with its variant marked failed the way reconciliation does."""

    def index_then_fail(ctx):
        index.index_stage(ctx)
        raise StageError("after index")

    run_id = publish(env, monkeypatch, n, stages={**FOUR, "index": index_then_fail})
    with session_scope(write=True) as s:
        s.execute(update(IndexVariant).values(status="failed"))
    monkeypatch.setitem(pipeline.STAGES, "index", index.index_stage)
    return run_id


def test_failed_variant_is_revived_on_retry(env, embedder, monkeypatch):
    """A variant marked failed is revived to building by its own run's retry and completes."""
    run_id = fail_in_index(env, monkeypatch)
    (before,) = variants()
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    (after,) = variants()
    assert (after.id, after.status) == (before.id, "ready") and count(after) == 3


def test_revival_is_refused_while_another_variant_is_building(
    env, embedder, monkeypatch
):
    """A failed variant is not revived while another variant of the same index is building."""
    monkeypatch.setenv("PIPELINE_STAGE_MAX_ATTEMPTS", "1")
    get_settings.cache_clear()
    run_id = fail_in_index(env, monkeypatch)
    publish(
        env, monkeypatch, 1, stages={k: v for k, v in FOUR.items() if k != "validate"}
    )
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert "variant_busy" in stage_of(run_id, "index").error["message"]
    assert variants()[0].status == "failed"


def test_carry_forward_records_copy_time(env, embedder, monkeypatch):
    """Carrying 300 stored records into a new variant completes; prints the index stage time for the record."""
    publish(env, monkeypatch, 0, size=300)
    took = []

    def timed(ctx):
        start = time.perf_counter()
        result = index.index_stage(ctx)
        took.append(time.perf_counter() - start)
        return result

    publish(env, monkeypatch, 1, size=1, stages={**FOUR, "index": timed})
    b = variants()[-1]
    print(f"carry-forward of 300 records plus 1 new: index stage {took[0]:.2f}s")
    assert count(b) == 301


def test_purged_variant_is_not_revived_by_retry(env, embedder, monkeypatch):
    """A purged variant stays purged when its run is retried: the index stage fails and no collection is re-created."""
    run_id = fail_in_index(env, monkeypatch)
    (before,) = variants()
    purge_variant(before.id, True, before.collection_name)
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    (after,) = variants()
    assert after.status == "purged"
    assert "purged" in stage_of(run_id, "index").error["message"]
    assert before.collection_name not in {
        c.name for c in chroma_client().list_collections()
    }
