"""POST /retrieval/search over real Chroma and a migrated file DB; vectors come from the hash-seeded fake embedder."""

import logging
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app import vector_store
from app.ai import FakeEmbeddings
from app.config import get_settings
from app.db import session_scope
from app.ingestion import index
from app.main import app
from app.models import Base, IndexVariant
from app.retrieval import search
from tests.integration import test_prepare_embed_stages as prepared
from tests.integration.test_index_stages import FOUR, drop_collections, variants  # noqa: F401
from tests.integration.test_prepare_embed_stages import (
    seed_run,
    with_embedding,
)
from tests.integration.test_vectors_api import N, paged

embedder = prepared.embedder  # sets the key and the fast backoff the stages need
URL = "/api/v1/retrieval/search"


def fake_embedding(model, dimensions, **kwargs):
    return FakeEmbeddings(size=dimensions or 1536)


@pytest.fixture
def api(env):
    return TestClient(app)


@pytest.fixture
def variant(env, embedder, monkeypatch):
    """A ready variant of N records whose vectors differ per text, indexed and queried by the same fake."""
    # The module patches the embedder itself, so the container's RAG_FAKE_AI must not swap in the global fake model.
    monkeypatch.setenv("RAG_FAKE_AI", "0")
    get_settings.cache_clear()
    monkeypatch.setattr(index, "embedding_model", fake_embedding)
    monkeypatch.setattr(search, "embedding_model", fake_embedding)
    seed_run(env, [paged(i) for i in range(N)], monkeypatch, stages=FOUR)
    (v,) = variants()
    return v


def post(api, variant, query="chunk number 7", **fields):
    return api.post(
        URL,
        json={
            "knowledge_base_id": "kb",
            "index_variant_id": variant.id,
            "query": query,
            **fields,
        },
    )


def test_raw_search_ranks_exact_text_first(api, variant):
    """AC5: the stored text as query ranks itself first at distance about 0, results ascend, the shape is complete."""
    body = post(api, variant, top_k=5).json()
    results = body["results"]
    assert results[0]["document"] == "chunk number 7"
    assert results[0]["distance"] == pytest.approx(0, abs=1e-5)
    assert [r["rank"] for r in results] == [1, 2, 3, 4, 5]
    distances = [r["distance"] for r in results]
    assert distances == sorted(distances)
    first = results[0]
    assert first["record_id"] == first["chunk_id"] == first["metadata"]["chunk_id"]
    assert first["chunk_url"] == f"/chunks/{first['chunk_id']}"
    assert body["index_variant"] == {
        "id": variant.id,
        "collection_name": variant.collection_name,
        "embedding_model": variant.embedding_model,
        "dimensions": variant.embedding_dimensions,
    }
    assert (
        body["embedding"]["estimated"] is True
        and body["embedding"]["tokens_estimated"] > 0
    )
    assert body["latency_ms"]["total"] >= body["latency_ms"]["search"] >= 0


def test_distances_equal_collection_query_distances(api, variant):
    """Guards the raw-distance finding: the response distances are Chroma's own, not langchain-converted scores."""
    vector = FakeEmbeddings(size=variant.embedding_dimensions).embed_query(
        "chunk number 3"
    )
    collection = vector_store.chroma_client().get_collection(variant.collection_name)
    expected = collection.query(query_embeddings=[vector], n_results=6)["distances"][0]
    body = post(api, variant, "chunk number 3", top_k=6).json()
    assert [r["distance"] for r in body["results"]] == pytest.approx(expected)
    assert body["metric"]["name"] == "cosine"
    assert "lower is closer" in body["metric"]["semantics"]


def test_metric_comes_from_collection_configuration(api, variant):
    """The metric name is the collection's real hnsw space even if the variant column says otherwise."""
    with session_scope(write=True) as s:
        s.execute(update(IndexVariant).values(distance_metric="l2"))
    assert post(api, variant).json()["metric"]["name"] == "cosine"


def test_search_filters_and_isolation(api, variant, add_variant):
    """Typed filters narrow results, a poisoned record never appears, and another KB's variant is 404."""
    table = post(api, variant, top_k=50, filters={"modality": "table"}).json()[
        "results"
    ]
    assert len(table) == 5 and all(r["metadata"]["has_table"] for r in table)
    collection = vector_store.chroma_client().get_collection(variant.collection_name)
    vector = FakeEmbeddings(size=variant.embedding_dimensions).embed_query(
        "chunk number 7"
    )
    collection.add(
        ids=["poison"], embeddings=[vector], documents=["p"],
        metadatas=[{"knowledge_base_id": "other", "index_variant_id": variant.id}],
    )  # fmt: skip
    ids = [r["record_id"] for r in post(api, variant, top_k=50).json()["results"]]
    assert "poison" not in ids
    other = add_variant("iv-other", kb_id="kb2")
    r = post(api, SimpleNamespace(id=other))
    assert r.status_code == 404 and r.json()["error"]["code"] == "variant_not_found"


def test_top_k_above_record_count(api, variant):
    """Characterization: Chroma 1.5.9 returns what exists when n_results exceeds the matches, for a filter and an empty collection."""
    assert len(post(api, variant, top_k=50).json()["results"]) == N
    assert post(api, variant, top_k=50, filters={"page": 99}).json()["results"] == []
    collection = vector_store.chroma_client().get_collection(variant.collection_name)
    collection.delete(ids=collection.get()["ids"])
    assert post(api, variant, top_k=50).json()["results"] == []


def test_query_embedding_ignores_global_embedding_change(
    api, env, variant, monkeypatch
):
    """AC5: after the global embedding model and saved config change, the query is still embedded with the variant's own."""
    monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")
    with_embedding(env, dimensions=64)
    seen = {}

    def spy(model, dimensions, **kwargs):
        seen.update(model=model, dimensions=dimensions)
        return fake_embedding(model, dimensions)

    monkeypatch.setattr(search, "embedding_model", spy)
    assert post(api, variant).status_code == 200
    assert seen["model"] == variant.embedding_model == "text-embedding-3-small"
    assert seen["dimensions"] in (None, variant.embedding_dimensions)


def test_search_does_not_persist(api, variant):
    """A search writes nothing: every table keeps its row count."""

    def counts():
        with session_scope() as s:
            return [
                s.scalar(select(func.count()).select_from(t))
                for t in Base.metadata.sorted_tables
            ]

    before = counts()
    assert post(api, variant).status_code == 200
    assert counts() == before


def test_search_errors_use_the_envelope(api, variant, monkeypatch):
    """top_k above the ceiling is 422, a missing key 503 openai_not_configured, a second search past the rate limit 429."""
    assert post(api, variant, top_k=51).status_code == 422
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    r = post(api, variant)
    assert r.status_code == 503 and r.json()["error"]["code"] == "openai_not_configured"
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("SEARCH_RATE_PER_MINUTE", "1")
    get_settings.cache_clear()
    search._search_times.clear()  # the two searches above already counted
    assert post(api, variant).status_code == 200
    r = post(api, variant)
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"
    assert int(r.headers["Retry-After"]) >= 1


def test_unknown_variant_does_not_use_the_search_quota(api, variant, monkeypatch):
    """A 404 for an unknown variant is not counted against the per-minute search limit."""
    monkeypatch.setenv("SEARCH_RATE_PER_MINUTE", "1")
    get_settings.cache_clear()
    search._search_times.clear()
    ghost = SimpleNamespace(id="missing")
    assert post(api, ghost).status_code == 404
    assert post(api, variant).status_code == 200


def test_search_logs_lengths_not_text(api, variant, caplog):
    """The log line carries the query length, never the query text."""
    with caplog.at_level(logging.INFO):
        post(api, variant, "a very private question")
    assert "query_len=23" in caplog.text and "private" not in caplog.text


def test_chroma_down_returns_503(api, variant, monkeypatch):
    """An unreachable Chroma is the vector_store_unavailable envelope."""

    def down():
        raise httpx.ConnectError("chroma down")

    monkeypatch.setattr(vector_store, "chroma_client", down)
    r = post(api, variant)
    assert (
        r.status_code == 503 and r.json()["error"]["code"] == "vector_store_unavailable"
    )
