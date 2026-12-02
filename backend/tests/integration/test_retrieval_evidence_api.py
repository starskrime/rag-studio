# ruff: noqa: F811
"""POST /retrieval/search in evidence mode and GET /retrieval-runs/{id} over real Chroma and a file DB, fake AI only."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app import vector_store
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.main import app
from app.models import Chunk, IndexVariant, RetrievalRun
from app.retrieval import search
from tests.integration.test_raw_search_api import post as raw_post
from tests.integration.test_retrieval_evidence import (  # noqa: F401
    PRESENT,
    QUERY,
    embedder,
    variant,
)


@pytest.fixture
def api(env):
    return TestClient(app)


def evidence(api, variant, **fields):
    return raw_post(api, variant, mode="evidence", **fields)


def run_count() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(RetrievalRun))


def test_evidence_response_shape_and_run_roundtrip(api, variant):
    """AC1: the evidence response has the ticket keys and GET /retrieval-runs/{id} returns the same stored run."""
    r = evidence(api, variant, top_k=5)
    assert r.status_code == 200
    body = r.json()
    assert {
        "retrieval_run_id", "query", "rewritten_query", "rewrite", "metric", "top_k",
        "score_threshold", "candidates", "sources", "budgets", "metrics",
        "retrieval_snapshot_id",
    } <= body.keys()  # fmt: skip
    assert body["sources"][0]["text"] == QUERY
    assert body["sources"][0]["assets"][0]["asset_id"] == PRESENT
    stored = api.get(f"/api/v1/retrieval-runs/{body['retrieval_run_id']}").json()
    for key in ("candidates", "metric", "metrics", "retrieval_snapshot_id", "top_k"):
        assert stored[key] == body[key]
    assert stored["config"]["top_k"] == 5
    assert all(s["evidence_available"] for s in stored["selected_sources"])


def test_status_codes(api, variant, add_variant):
    """Every documented failure maps to its status and code, before any run is written."""
    other = add_variant("iv-other", kb_id="kb2")
    cases = [
        ({"index_variant_id": other}, 404, "variant_not_found"),
        ({"score_threshold": -1}, 422, "validation_error"),
        ({"top_k": 51}, 422, "validation_error"),
        ({"query": "x" * 4001}, 422, "validation_error"),
        ({"config_version_id": "nope"}, 404, "not_found"),
        ({"query_rewrite_prompt_version_id": "nope"}, 422, "validation_error"),
    ]
    for fields, status, code in cases:
        r = evidence(api, variant, **fields)
        assert (r.status_code, r.json()["error"]["code"]) == (status, code), fields
    r = raw_post(api, variant, score_threshold=0.5)  # evidence-only field in raw mode
    assert r.status_code == 422
    for state, status in (("building", 409), ("purged", 410)):
        write_with_retry(
            lambda s, state=state: s.execute(update(IndexVariant).values(status=state))
        )
        assert evidence(api, variant).status_code == status
    assert api.get("/api/v1/retrieval-runs/missing").status_code == 404
    assert run_count() == 0


def test_run_survives_chunk_deletion_with_evidence_unavailable(api, variant):
    """AC12: after a chunk row is deleted the stored run still reads, flags the source unavailable, keeps sent_text."""
    body = evidence(api, variant, top_k=3).json()
    first = body["sources"][0]
    write_with_retry(lambda s: s.delete(s.get(Chunk, first["chunk_id"])))
    stored = api.get(f"/api/v1/retrieval-runs/{body['retrieval_run_id']}").json()
    gone = stored["selected_sources"][0]
    assert (
        gone["evidence_available"] is False and gone["sent_text"] == first["sent_text"]
    )
    assert all(s["evidence_available"] for s in stored["selected_sources"][1:])


def test_failure_does_not_write_completed_run(api, variant, monkeypatch):
    """A Chroma outage is 503 vector_store_unavailable and leaves no run behind."""

    def down():
        raise httpx.ConnectError("down")

    monkeypatch.setattr(vector_store, "chroma_client", down)
    r = evidence(api, variant)
    assert (
        r.status_code == 503 and r.json()["error"]["code"] == "vector_store_unavailable"
    )
    assert run_count() == 0


def test_evidence_route_is_rate_limited(api, variant, monkeypatch):
    """The evidence route itself answers 429 rate_limited past the per-minute search quota."""
    monkeypatch.setenv("SEARCH_RATE_PER_MINUTE", "1")
    get_settings.cache_clear()
    search._search_times.clear()
    assert evidence(api, variant).status_code == 200
    r = evidence(api, variant)
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


def test_raw_mode_unchanged(api, variant):
    """Raw mode still returns the T13 shape and writes no retrieval run."""
    body = raw_post(api, variant).json()
    assert body["mode"] == "raw" and body["results"][0]["chunk_url"].startswith(
        "/chunks/"
    )
    assert run_count() == 0


def test_openapi_has_both_routes(api):
    """The OpenAPI document lists the search route and the retrieval-run read route."""
    paths = api.get("/openapi.json").json()["paths"]
    assert (
        "/api/v1/retrieval/search" in paths
        and "/api/v1/retrieval-runs/{run_id}" in paths
    )
