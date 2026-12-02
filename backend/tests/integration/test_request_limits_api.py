import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.db import session_scope
from app.models import KnowledgeBase

pytestmark = pytest.mark.integration

KBS = "/api/v1/knowledge-bases"


def kb_count() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(KnowledgeBase))


@pytest.fixture
def client(make_client, migrated_db, monkeypatch):
    """The real app with its limiter at the documented defaults, set explicitly here."""
    monkeypatch.setenv("RATE_LIMIT_EXPENSIVE_PER_MIN", "20")
    monkeypatch.setenv("MAX_JSON_BODY_BYTES", "1048576")
    get_settings.cache_clear()
    return make_client()


def test_search_flood_is_429_with_the_shared_envelope(client):
    """Thirty searches in a minute hit a 429 with Retry-After before the thirtieth, every body is the envelope."""
    responses = [
        client.post("/api/v1/retrieval/search", json={"query": "q"}) for _ in range(30)
    ]
    codes = [r.status_code for r in responses]
    assert 429 in codes[:29]
    for r in responses:
        assert {"code", "message", "correlation_id"} <= r.json()["error"].keys()
    limited = next(r for r in responses if r.status_code == 429)
    assert int(limited.headers["Retry-After"]) >= 1


def test_oversized_json_is_413_and_creates_nothing(client):
    """A 2 MB JSON body is refused with payload_too_large and no row; a normal create still works."""
    before = kb_count()
    big = client.post(KBS, json={"name": "x" * 2_000_000})
    assert big.status_code == 413 and big.json()["error"]["code"] == "payload_too_large"
    assert kb_count() == before
    assert client.post(KBS, json={"name": "ok"}).status_code == 201
