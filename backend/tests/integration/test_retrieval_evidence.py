"""Evidence retrieval over real Chroma and a file DB; fake embeddings and the fake chat model, no network."""

import asyncio
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import create_engine, func, inspect, select, update

from app import vector_store
from app.ai import FAIL_MARKER, FakeChatModel, FakeEmbeddings
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.ingestion import index
from app.models import (
    Artifact,
    Chunk,
    ConfigVersion,
    IndexRecord,
    IndexVariant,
    RetrievalRun,
    RunSnapshot,
)
from app.pipeline_config import save_version
from app.retrieval import search
from tests.integration import test_index_stages as stages
from tests.integration import test_raw_search_api as raw
from tests.integration.test_prepare_embed_stages import seed_run, with_embedding
from tests.integration.test_vectors_api import paged

embedder = raw.embedder
drop_collections = stages.drop_collections
fake_embedding = raw.fake_embedding


def test_retrieval_runs_table_exists(migrated_db):
    """The migration creates retrieval_runs with its indexes and the unique message_id."""
    engine = create_engine(f"sqlite:///{migrated_db}")
    try:
        insp = inspect(engine)
        indexes = {i["name"]: i for i in insp.get_indexes("retrieval_runs")}
    finally:
        engine.dispose()
    assert {
        "ix_retrieval_runs_message_id",
        "ix_retrieval_runs_knowledge_base_id",
        "ix_retrieval_runs_created_at",
    } <= indexes.keys()
    assert indexes["ix_retrieval_runs_message_id"]["unique"]


QUERY = "chunk number 7"
HISTORY = [
    search.HistoryMessage(role="user", content="tell me about chunk 7"),
    search.HistoryMessage(role="assistant", content="it is a chunk"),
]
PRESENT, MISSING = (
    str(uuid.uuid4()),
    str(uuid.uuid4()),
)  # artifacts of chunks 7 (file stored) and 6 (file gone)


def run(variant, query=QUERY, **kwargs):
    return asyncio.run(search.retrieve("kb", variant.id, query, **kwargs))


def runs() -> list[RetrievalRun]:
    with session_scope() as s:
        return list(s.scalars(select(RetrievalRun).order_by(RetrievalRun.created_at)))


def with_retrieval(env: str, **fields) -> str:
    """A saved config version whose retrieval group has `fields` changed."""

    def save(s):
        v = s.get(ConfigVersion, env)
        eff = {**v.effective, "retrieval": {**v.effective["retrieval"], **fields}}
        return save_version(
            s, v.profile_id, effective=eff, note=None, parent_revision=v.revision
        )[0].id

    return write_with_retry(save)


def snapshot_canonical(snapshot_id: str) -> dict:
    with session_scope() as s:
        return s.get(RunSnapshot, snapshot_id).canonical


@pytest.fixture
def variant(request, env, embedder, monkeypatch, storage_root):
    """A ready variant of 25 records indexed by the fake embedder; chunk 7 has an image file, chunk 6 an image row
    whose file is gone. Indirect param `"e1"`: every chunk cites source element e1 (chunks are immutable afterwards)."""
    monkeypatch.setenv("RAG_FAKE_AI", "0")  # the module patches the embedder itself
    get_settings.cache_clear()
    monkeypatch.setattr(index, "embedding_model", raw.fake_embedding)
    monkeypatch.setattr(search, "embedding_model", raw.fake_embedding)
    specs = [paged(i) for i in range(25)]
    for chunk, _ in specs:
        chunk["source_elements"] = (
            [{"element_id": request.param}] if hasattr(request, "param") else []
        )
    for i, artifact_id in ((7, PRESENT), (6, MISSING)):
        specs[i][0]["asset_refs"] = [
            {"artifact_id": artifact_id, "kind": "image", "role": "own"}
        ]
    run_id = seed_run(env, specs, monkeypatch, stages=stages.FOUR)
    (storage_root / "a").mkdir(parents=True)
    (storage_root / "a/present.png").write_bytes(b"png")

    def insert(s):
        for artifact_id, name in ((PRESENT, "a/present.png"), (MISSING, "a/gone.png")):
            s.add(
                Artifact(
                    id=artifact_id, run_id=run_id, document_version_id="v0", kind="image",
                    relative_path=name, mime="image/png", sha256="x", bytes=3,
                    page_number=1, bbox_pts=[0, 0, 1, 1], provenance={},
                    created_at=datetime.now(UTC),
                )
            )  # fmt: skip

    write_with_retry(insert)
    (v,) = stages.variants()
    return v


def test_evidence_resolves_original_text_and_assets_not_search_text(env, variant):
    """AC1: ranked sources S1..Sn carry the chunk's original text and assets, and the run is persisted."""
    with session_scope() as s:
        chunk = s.scalar(select(Chunk).where(Chunk.original_text == QUERY))
    resp = run(variant, overrides={"retrieval": {"top_k": 5}})
    assert [c["rank"] for c in resp.candidates] == [1, 2, 3, 4, 5]
    distances = [c["distance"] for c in resp.candidates]
    assert distances == sorted(distances)
    assert [s.source_id for s in resp.sources] == [f"S{i}" for i in range(1, 6)]
    first = resp.sources[0]
    assert first.text == QUERY and first.chunk_id == chunk.id
    assert [a.asset_id for a in first.assets] == [PRESENT]
    (row,) = runs()
    assert row.id == resp.retrieval_run_id
    assert row.selected_sources[0]["sent_text"].startswith('<evidence id="S1"')
    assert "path" not in row.selected_sources[0]["assets"][0]


def test_top_k_default_and_override_recorded_in_snapshot(env, variant):
    """AC2: eight candidates by default, top_k=3 gives three and the override is frozen in the snapshot."""
    assert len(run(variant).candidates) == 8
    resp = run(variant, overrides={"retrieval": {"top_k": 3}})
    assert len(resp.candidates) == 3
    canonical = snapshot_canonical(resp.retrieval_snapshot_id)
    assert canonical["overrides"] == {"retrieval": {"top_k": 3}}
    assert canonical["config"]["effective"]["retrieval"]["top_k"] == 3
    assert runs()[-1].config["top_k"] == 3


def test_threshold_drops_stay_in_trace(env, variant):
    """AC3: hits above the distance threshold are not selected but stay in candidates with their reason."""
    resp = run(variant, overrides={"retrieval": {"score_threshold": 0.001}})
    assert [s.text for s in resp.sources] == [QUERY]
    reasons = {c["dropped_reason"] for c in resp.candidates[1:]}
    assert reasons == {"above_distance_threshold"}
    assert resp.candidates[0]["selected"] and resp.score_threshold == 0.001
    assert resp.metrics["counts"]["after_threshold"] == 1


def test_cross_kb_variant_is_404_and_poisoned_record_never_selected(
    env, variant, add_variant
):
    """AC7: another KB's variant is 404, a foreign-KB record in this collection is filtered out and, with the
    filter bypassed, resolve_chunks drops a chunk of another KB or outside the manifest as scope_mismatch."""
    other = add_variant("iv-other", kb_id="kb2")
    with pytest.raises(ApiError) as err:
        run(SimpleNamespace(id=other))
    assert err.value.status_code == 404
    vector = FakeEmbeddings(size=variant.embedding_dimensions).embed_query(QUERY)
    collection = vector_store.chroma_client().get_collection(variant.collection_name)
    collection.add(
        ids=["poison"], embeddings=[vector], documents=["p"],
        metadatas=[{"knowledge_base_id": "kb2", "index_variant_id": variant.id}],
    )  # fmt: skip
    resp = run(variant, overrides={"retrieval": {"top_k": 30}})
    assert "poison" not in {c["chunk_id"] for c in resp.candidates}
    with session_scope() as s:
        chunk_id = s.scalar(select(Chunk.id).where(Chunk.original_text == QUERY))
    for kb_id, variant_id in (("kb2", variant.id), ("kb", other)):
        chunks, dropped = search.resolve_chunks(kb_id, variant_id, [chunk_id, "gone"])
        assert chunks == {}
        assert dropped == {chunk_id: "scope_mismatch", "gone": "chunk_unavailable"}


def test_query_uses_variant_model_after_global_change(env, variant, monkeypatch):
    """AC8: after the global embedding model changes, the query is still embedded with the variant's model."""
    monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")
    with_embedding(env, dimensions=64)
    seen = {}

    def spy(model, dimensions, **kwargs):
        seen.update(model=model, dimensions=dimensions)
        return fake_embedding(model, dimensions)

    monkeypatch.setattr(search, "embedding_model", spy)
    assert run(variant).sources
    assert seen["model"] == variant.embedding_model == "text-embedding-3-small"
    assert seen["dimensions"] in (None, variant.embedding_dimensions)


def test_dimension_incompatible_variant_is_409(env, variant):
    """AC8: a query vector whose size differs from the variant's dimensions is 409 and writes no run."""
    write_with_retry(
        lambda s: s.execute(update(IndexVariant).values(embedding_dimensions=8))
    )
    with pytest.raises(ApiError) as err:
        run(variant)
    assert err.value.status_code == 409 and err.value.code == "dimension_mismatch"
    assert runs() == []


@pytest.fixture
def rewriting(env, variant, monkeypatch):
    """A config version with rewrite on, the fake chat model, and a spy on the text that gets embedded."""
    monkeypatch.setattr(search, "chat_model", lambda *a, **k: FakeChatModel())
    embedded = []
    real = search.embed_query

    async def spy(variant, snapshot, text):
        embedded.append(text)
        return await real(variant, snapshot, text)

    monkeypatch.setattr(search, "embed_query", spy)
    return SimpleNamespace(
        config=with_retrieval(env, rewrite_enabled=True), embedded=embedded
    )


def test_rewrite_runs_with_history_and_records_prompt_version_and_usage(
    variant, rewriting
):
    """AC9: with history the rewrite is embedded, and its prompt version, messages and usage are stored."""
    resp = run(variant, history=HISTORY, config_version_id=rewriting.config)
    assert resp.rewrite["status"] == "rewritten"
    assert resp.rewritten_query.startswith("fake rewrite")
    assert rewriting.embedded == [resp.rewritten_query]
    assert resp.rewrite["prompt_version_id"] and resp.rewrite["usage"]["total_tokens"]
    (row,) = runs()
    assert row.rewrite_prompt_version_id == resp.rewrite["prompt_version_id"]
    assert "tell me about chunk 7" in row.rewrite_usage["rendered_messages"]["user"]


def test_rewrite_failure_falls_back_visibly(variant, rewriting):
    """AC9: a failing rewrite call embeds the original query and shows the error in the response and the run."""
    history = [search.HistoryMessage(role="user", content=FAIL_MARKER), HISTORY[1]]
    resp = run(variant, history=history, config_version_id=rewriting.config)
    assert resp.rewrite["status"] == "failed_fallback"
    assert resp.rewrite["error"]["code"] == "bad_request"
    assert resp.rewritten_query is None and rewriting.embedded == [QUERY]
    assert runs()[0].rewrite_usage["error"]["code"] == "bad_request"


def test_empty_history_makes_no_llm_call(env, variant, rewriting, monkeypatch):
    """AC9: no history, or rewrite off, never calls the chat model."""

    def boom(*a, **k):
        raise AssertionError("chat model must not be called")

    monkeypatch.setattr(search, "chat_model", boom)
    assert (
        run(variant, config_version_id=rewriting.config).rewrite["status"]
        == "no_history"
    )
    off = run(variant, history=HISTORY, config_version_id=env)
    assert off.rewrite["status"] == "disabled"


@pytest.mark.parametrize("reply", ["   ", "x" * 501])
def test_rewrite_empty_or_too_long_falls_back(variant, rewriting, monkeypatch, reply):
    """AC9: an empty or over-long rewrite is not used and not truncated; the original query is embedded."""

    async def ainvoke(messages):
        return SimpleNamespace(content=reply, usage_metadata={"total_tokens": 1})

    monkeypatch.setattr(
        search, "chat_model", lambda *a, **k: SimpleNamespace(ainvoke=ainvoke)
    )
    resp = run(variant, history=HISTORY, config_version_id=rewriting.config)
    assert resp.rewrite["status"] == "failed_fallback"
    assert resp.rewrite["error"]["code"] == "invalid_rewrite"
    assert rewriting.embedded == [QUERY]


def test_retrieval_only_change_makes_new_snapshot_without_index_writes(env, variant):
    """AC10: a retrieval-only change gives a new snapshot, identical config reuses one, the index is untouched."""

    def index_state():
        with session_scope() as s:
            return stages.count(variant), s.scalar(
                select(func.count()).select_from(IndexRecord)
            )

    before = index_state()
    a = run(variant, overrides={"retrieval": {"top_k": 3}})
    b = run(variant, overrides={"retrieval": {"top_k": 4}})
    c = run(variant, overrides={"retrieval": {"top_k": 3}})
    assert a.retrieval_snapshot_id != b.retrieval_snapshot_id
    assert a.retrieval_snapshot_id == c.retrieval_snapshot_id
    assert index_state() == before and len(stages.variants()) == 1


def test_frozen_snapshot_survives_new_config_and_code_revision(
    env, variant, monkeypatch
):
    """A caller-supplied retrieval snapshot is reused as is: a new default config and a new git revision do not change it."""
    frozen = run(variant).retrieval_snapshot_id
    with_retrieval(env, top_k=3)
    monkeypatch.setenv("GIT_REVISION", "other")
    get_settings.cache_clear()
    assert run(variant).retrieval_snapshot_id != frozen
    assert run(variant, snapshot_id=frozen).retrieval_snapshot_id == frozen


def test_snapshot_of_another_variant_or_kind_is_409(env, variant):
    """A snapshot that is not a retrieval snapshot of this variant is refused with snapshot_mismatch."""
    canonical = snapshot_canonical(run(variant).retrieval_snapshot_id)

    def add(s):
        other = RunSnapshot(
            kind="retrieval", canonical={**canonical, "index_variant_id": "other"},
            hash="other", created_at=datetime.now(UTC),
        )  # fmt: skip
        s.add(other)
        s.flush()
        return other.id

    for snapshot_id in (write_with_retry(add), variant.ingestion_snapshot_id):
        with pytest.raises(ApiError) as err:
            run(variant, snapshot_id=snapshot_id)
        assert (err.value.status_code, err.value.code) == (409, "snapshot_mismatch")


def test_retrieve_itself_is_not_rate_limited(env, variant, monkeypatch):
    """The per-minute search limiter lives in the routes: a batch of direct retrieve calls is never throttled."""
    monkeypatch.setenv("SEARCH_RATE_PER_MINUTE", "5")
    get_settings.cache_clear()
    search._search_times.clear()
    for _ in range(40):
        run(variant)


def test_missing_asset_file_and_deleted_chunk_still_200(env, variant):
    """AC12: a vanished asset file is listed unavailable and a deleted chunk is dropped, neither raises."""
    with session_scope() as s:
        ids = dict(s.execute(select(Chunk.original_text, Chunk.id)).all())
    write_with_retry(lambda s: s.delete(s.get(Chunk, ids["chunk number 8"])))
    resp = run(variant, overrides={"retrieval": {"top_k": 30}})
    gone = next(s for s in resp.sources if s.text == "chunk number 6")
    assert gone.assets == []
    assert gone.images_dropped[0]["reason"] == "asset_unavailable"
    dropped = {c["chunk_id"]: c["dropped_reason"] for c in resp.candidates}
    assert dropped[ids["chunk number 8"]] == "chunk_unavailable"


@pytest.mark.parametrize(("status", "code"), [("building", 409), ("purged", 410)])
def test_unready_variant_is_refused(env, variant, status, code):
    """AC13: a building variant is 409 and a purged one 410, with no run written."""
    write_with_retry(lambda s: s.execute(update(IndexVariant).values(status=status)))
    with pytest.raises(ApiError) as err:
        run(variant)
    assert err.value.status_code == code and runs() == []


def test_chroma_outage_raises_and_writes_no_run(env, variant, monkeypatch):
    """A Chroma outage propagates as a transport error and leaves no retrieval run."""

    def down():
        raise httpx.ConnectError("down")

    monkeypatch.setattr(vector_store, "chroma_client", down)
    with pytest.raises(httpx.ConnectError):
        run(variant)
    assert runs() == []


def test_old_and_new_variants_queryable_side_by_side(env, variant, monkeypatch):
    """AC11: two variants of one KB each return only their own records."""
    seed_run(
        env, [paged(i) for i in range(25)], monkeypatch, key="k2", version="v1",
        stages=stages.FOUR, config=with_embedding(env, dimensions=64),
    )  # fmt: skip
    old, new = stages.variants()
    ids = {
        v.id: {
            c["chunk_id"]
            for c in run(v, overrides={"retrieval": {"top_k": 30}}).candidates
        }
        for v in (old, new)
    }
    assert ids[old.id] and ids[new.id] and not ids[old.id] & ids[new.id]
