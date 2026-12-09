"""A stored connection (`conn:`) pointed at the stack's llama.cpp router `/v1`: index, search, and the key kept out of snapshots and responses. No paid calls."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.local_models import served_models
from app.main import app
from app.models import EmbeddingConnection, PipelineRun, RunSnapshot
from tests.integration.test_index_stages import FOUR, drop_collections, variants  # noqa: F401
from tests.integration.test_prepare_embed_stages import (
    records,
    seed_run,
    text_chunk,
    with_embedding,
)

pytestmark = pytest.mark.integration
CANARY = "sk-canary-7f3e1c"  # sent as the connection key; the router ignores it


@pytest.fixture
def api(env, monkeypatch):
    """A client with no OpenAI key and real AI paths, skipped when the stack's router serves no model."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("RAG_FAKE_AI", "0")
    monkeypatch.setenv("PIPELINE_BACKOFF_BASE_S", "0.01")
    get_settings.cache_clear()
    if not served_models():
        pytest.skip(
            "the embeddings router serves no model (compose profile local-embeddings)"
        )
    return TestClient(app)


def test_connection_indexes_and_searches_without_leaking_the_key(
    env, api, monkeypatch, caplog
):
    """A conn: run embeds through the server, skips over-long chunks, searches with hits, and never stores or returns the key."""
    body = {
        "name": "router",
        "base_url": f"{get_settings().local_embeddings_url}/v1",
        "model": next(iter(served_models())),
        "api_key": CANARY,
    }
    responses = [api.post("/api/v1/embeddings/connections", json=body)]
    assert responses[0].status_code == 201, responses[0].text
    assert responses[0].json()["dimensions"] == 384
    write_with_retry(
        lambda s: s.execute(
            update(EmbeddingConnection)
            .where(EmbeddingConnection.name == "router")
            .values(max_input_tokens=10)
        )
    )
    config = with_embedding(env, model="conn:router", dimensions=None)
    specs = [text_chunk(f"chunk number {i}") for i in range(4)]
    run_id = seed_run(
        env, [*specs, text_chunk("word " * 20)], monkeypatch, stages=FOUR, config=config
    )

    statuses = [(r.status, r.reason) for r in records(run_id)]
    assert statuses == [("indexed", None)] * 4 + [
        ("skipped", "exceeds_embedding_context")
    ]
    with session_scope() as s:
        snap = s.get(RunSnapshot, s.get(PipelineRun, run_id).snapshot_id).canonical
    caps = snap["models"]["embedding"]["capabilities"]
    assert (caps["base_url"], caps["model"]) == (body["base_url"], body["model"])
    assert CANARY not in str(snap)

    (variant,) = variants()
    search = api.post(
        "/api/v1/retrieval/search",
        json={
            "knowledge_base_id": "kb",
            "index_variant_id": variant.id,
            "query": "chunk number 2",
        },
    )
    assert search.status_code == 200, search.text
    assert search.json()["results"][0]["document"] == "chunk number 2"
    responses += [
        search,
        api.get("/api/v1/embeddings/connections"),
        api.get("/api/v1/embeddings/models"),
        api.post("/api/v1/embeddings/connections/router/test"),
    ]
    assert all(r.status_code < 400 for r in responses)
    assert not [r.url for r in responses if CANARY in r.text]
    assert CANARY not in caplog.text
