"""Raw search: request validation, the query embedding contract, provider errors and the rate limit. No network."""

import asyncio
from types import SimpleNamespace

import httpx
import openai
import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding

from app.errors import ApiError
from app.main import app
from app.retrieval import search

VALID = {"knowledge_base_id": "kb", "index_variant_id": "iv", "query": "q"}


def snapshot(model="text-embedding-3-small", dimensions=768):
    return {
        "models": {
            "embedding": {"id": model, "applied_params": {"dimensions": dimensions}}
        },
        "config": {"effective": {"embedding": {"timeout_s": 7, "max_retries": 2}}},
    }


@pytest.fixture
def recorded(monkeypatch):
    """Records the arguments `embed_query` passes to the embedding factory and returns a fake of that width."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    seen = {}

    def factory(model, dimensions, **kwargs):
        seen.update(model=model, dimensions=dimensions, **kwargs)
        return DeterministicFakeEmbedding(size=seen.get("width", dimensions))

    monkeypatch.setattr(search, "embedding_model", factory)
    return seen


@pytest.mark.parametrize(
    "extra",
    [{"collection_name": "x"}, {"where": {}}, {"mode": "bogus"}],
)
def test_search_body_rejects_collection_name_where_and_unknown_mode(extra):
    """AC6: a client cannot name a collection, send a Chroma where, or ask for an unknown mode."""
    r = TestClient(app).post("/api/v1/retrieval/search", json={**VALID, **extra})
    assert r.status_code == 422


@pytest.mark.parametrize(
    "bad",
    [{"query": ""}, {"query": "x" * 4001}, {"top_k": 0}, {"top_k": 51}],
)
def test_query_length_and_top_k_bounds(bad):
    """The query is 1..4000 characters and top_k is 1..SEARCH_TOP_K_MAX; anything else is 422, never clamped."""
    r = TestClient(app).post("/api/v1/retrieval/search", json={**VALID, **bad})
    assert r.status_code == 422


def test_embed_query_uses_variant_model_and_dimensions(monkeypatch, recorded):
    """AC5: the model and width come from the variant's snapshot, not from the current global embedding setting."""
    monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")
    search.get_settings.cache_clear()
    variant = SimpleNamespace(embedding_dimensions=768)
    vector = asyncio.run(search.embed_query(variant, snapshot(), "q"))
    assert len(vector) == 768
    assert recorded["model"] == "text-embedding-3-small"
    assert (recorded["timeout_s"], recorded["max_retries"]) == (7, 2)


def test_embed_query_dimension_mismatch_is_409(recorded):
    """A query vector of another width than the index is a 409 naming both, never a Chroma error."""
    recorded["width"] = 4
    with pytest.raises(ApiError) as e:
        asyncio.run(
            search.embed_query(
                SimpleNamespace(embedding_dimensions=3), snapshot(dimensions=3), "q"
            )
        )
    assert e.value.status_code == 409 and e.value.details == {"expected": 3, "got": 4}


def test_missing_key_is_503_openai_not_configured(monkeypatch):
    """Without a key and without the fake switch the preflight is a 503 and spends no rate quota."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("RAG_FAKE_AI", "0")
    before = len(search._search_times)
    with pytest.raises(ApiError) as e:
        search.check_search_rate()
    assert len(search._search_times) == before
    assert e.value.status_code == 503 and e.value.code == "openai_not_configured"


def test_provider_failure_is_502_embedding_failed(monkeypatch):
    """A provider error becomes a 502 whose message carries neither the query nor the key."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")

    class Failing:
        async def aembed_query(self, text):
            raise openai.APIConnectionError(request=httpx.Request("POST", "http://x"))

    monkeypatch.setattr(search, "embedding_model", lambda *a, **k: Failing())
    with pytest.raises(ApiError) as e:
        asyncio.run(
            search.embed_query(
                SimpleNamespace(embedding_dimensions=3), snapshot(), "my private query"
            )
        )
    assert e.value.status_code == 502 and e.value.code == "embedding_failed"
    assert "my private query" not in e.value.message + str(e.value.details)


def test_connection_failure_is_502_with_actionable_code(monkeypatch):
    """A connection search failure names the cause (unreachable) instead of a generic provider error."""

    class Failing:
        async def aembed_query(self, text):
            raise openai.APIConnectionError(request=httpx.Request("POST", "http://x"))

    monkeypatch.setattr(search, "embedding_model", lambda *a, **k: Failing())
    with pytest.raises(ApiError) as e:
        asyncio.run(
            search.embed_query(
                SimpleNamespace(embedding_dimensions=3), snapshot("conn:lab"), "q"
            )
        )
    assert (e.value.status_code, e.value.code) == (502, "connection_unreachable")
    assert "sk-secret" not in e.value.message


def test_rate_limit_returns_429_with_retry_after(monkeypatch):
    """The 31st search inside a minute is a 429 with Retry-After; a minute later the window is free again."""
    now = [100.0]
    monkeypatch.setattr(search, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setenv("SEARCH_RATE_PER_MINUTE", "2")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-x")
    for _ in range(2):
        search.check_search_rate()
    with pytest.raises(ApiError) as e:
        search.check_search_rate()
    assert e.value.status_code == 429 and e.value.headers == {"Retry-After": "60"}
    now[0] += 61
    search.check_search_rate()


def local_snapshot():
    snap = snapshot("hf:org/name@aaaaaaa", None)
    snap["models"]["embedding"]["capabilities"] = {
        "repo_id": "org/name",
        "revision": "a" * 40,
        "query_prefix": "query: ",
        "document_prefix": "passage: ",
        "max_input_tokens": 512,
    }
    return snap


def test_local_query_gets_query_prefix_without_openai_key(monkeypatch):
    """A local index embeds the query with the model's query prefix and needs no OpenAI key."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("RAG_FAKE_AI", "0")
    monkeypatch.setattr(search, "local_problem", lambda caps: None)
    seen = []

    class Recording(DeterministicFakeEmbedding):
        async def aembed_query(self, text):
            seen.append(text)
            return await super().aembed_query(text)

    monkeypatch.setattr(
        search, "embedding_model", lambda model, dims, **kw: Recording(size=384)
    )
    search.check_search_rate(True)
    variant = SimpleNamespace(embedding_dimensions=384)
    asyncio.run(search.embed_query(variant, local_snapshot(), "q"))
    assert seen == ["query: q"]


def test_local_query_without_running_model_is_503(monkeypatch):
    """A local index whose model is not served by the router is a 503 with the start command, before any embedding."""
    monkeypatch.setattr(search, "local_problem", lambda caps: "Start org/name@aaaaaaa")
    monkeypatch.setattr(search, "embedding_model", None)
    with pytest.raises(ApiError) as e:
        asyncio.run(
            search.embed_query(
                SimpleNamespace(embedding_dimensions=384), local_snapshot(), "q"
            )
        )
    assert e.value.status_code == 503 and e.value.code == "local_embeddings_unavailable"
