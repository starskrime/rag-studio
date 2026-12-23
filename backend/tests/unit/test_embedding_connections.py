"""Embedding connections: a user-hosted OpenAI-compatible server stored as conn:<name>."""

import json

import httpx
import openai
import pytest
from langchain_openai import OpenAIEmbeddings
from sqlalchemy import update

from app.ai import connection_error, embedding_model
from app.config import get_settings
from app.db import get_engine, session_scope
from app.models import Base, EmbeddingConnection, IndexVariant
from app.pipeline_config import estimate_cost, load_catalog
from tests.fakes import api_error

CANARY = "sk-canary-0123456789"
ARGS = {"batch_size": 10, "timeout_s": 5, "max_retries": 0}


def lab() -> EmbeddingConnection:
    return EmbeddingConnection(
        name="lab",
        base_url="http://lab:8080/v1",
        model="bge",
        api_key=CANARY,
        dimensions=768,
    )


@pytest.fixture
def db(sqlite_env):
    get_settings.cache_clear()
    Base.metadata.create_all(get_engine())
    with session_scope(write=True) as session:
        session.add(lab())


def test_catalog_lists_connection_without_key(db):
    """A stored connection is an embedding model in the catalog, and its key never leaves the row."""
    with session_scope() as session:
        entry = load_catalog(session)["conn:lab"]
    assert entry["kind"] == "embedding" and entry["runtime"] == "openai-compatible"
    assert (entry["base_url"], entry["model"], entry["dimensions"]) == (
        "http://lab:8080/v1",
        "bge",
        768,
    )
    assert entry["max_input_tokens"] == 8191 and entry["supports_dimensions"] is False
    assert CANARY not in json.dumps(entry)


def test_connection_cost_is_zero():
    """A user-hosted server costs the app nothing, so experiments never price it as a paid model."""
    assert estimate_cost({"models": {}}, "conn:lab", 1000) == 0


def test_embedding_model_uses_the_connection(monkeypatch):
    """conn: embeds through the row's URL, model and key, with no dimensions parameter."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RAG_FAKE_AI", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-dummy")
    model = embedding_model("conn:lab", 256, connection=lab(), **ARGS)
    assert isinstance(model, OpenAIEmbeddings)
    assert (model.model, model.dimensions) == ("bge", None)
    assert model.openai_api_base == "http://lab:8080/v1"
    assert model.openai_api_key.get_secret_value() == CANARY


def test_keyless_connection_builds_a_client(monkeypatch):
    """A server without a key still gets a client: the openai SDK refuses an empty key."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RAG_FAKE_AI", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    row = lab()
    row.api_key = ""
    model = embedding_model("conn:lab", 256, connection=row, **ARGS)
    assert model.openai_api_key.get_secret_value()


@pytest.mark.parametrize(
    ("exc", "message"),
    [
        (
            openai.APIConnectionError(request=httpx.Request("POST", "http://lab")),
            (
                "connection_unreachable",
                "The embedding server did not answer. Check the URL and that it is running.",
            ),
        ),
        (
            api_error(openai.AuthenticationError, 401),
            (
                "connection_key_rejected",
                "The embedding server rejected the key. Check the secret key.",
            ),
        ),
        (
            api_error(openai.PermissionDeniedError, 403),
            (
                "connection_key_rejected",
                "The embedding server rejected the key. Check the secret key.",
            ),
        ),
        (
            api_error(openai.NotFoundError, 404),
            (
                "connection_failed",
                "The embedding server returned HTTP 404. Check the model name and URL.",
            ),
        ),
        (ValueError("not http"), None),
    ],
)
def test_connection_error_messages(exc, message):
    """Server failures become an actionable code and message that never echo the server's body."""
    assert connection_error(exc) == message


@pytest.fixture
def api(db, tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RAG_FAKE_AI", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-dummy")
    monkeypatch.setenv("HF_MODELS_DIR", str(tmp_path))
    get_settings.cache_clear()
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


def server(monkeypatch, result) -> None:
    """Make every OpenAI-compatible embed call return a 3-dim vector, or raise `result`."""

    def embed_query(self, text):
        if isinstance(result, Exception):
            raise result
        return [0.0, 0.0, 0.0]

    monkeypatch.setattr(OpenAIEmbeddings, "embed_query", embed_query)


NEW = {
    "name": "lab-2",
    "base_url": "https://emb.example/v1",
    "model": "e5",
    "api_key": CANARY,
}


def test_add_connection_probes_and_hides_key(api, monkeypatch, caplog, capsys):
    """Adding a connection stores the measured dimension and the key appears in no response or log."""
    server(monkeypatch, None)
    created = api.post("/api/v1/embeddings/connections", json=NEW)
    listed = api.get("/api/v1/embeddings/connections")
    assert created.status_code == 201
    assert created.json()["dimensions"] == 3 and created.json()["key_set"] is True
    names = [c["name"] for c in listed.json()]
    assert names == ["lab", "lab-2"]
    out = capsys.readouterr()
    for text in (created.text, listed.text, caplog.text, out.out, out.err):
        assert CANARY not in text


@pytest.mark.parametrize(
    "body",
    [
        {**NEW, "name": "Lab 2"},
        {**NEW, "name": "x" * 41},
        {**NEW, "base_url": "ftp://emb.example"},
        {**NEW, "base_url": "emb.example/v1"},
        {**NEW, "extra": 1},
    ],
)
def test_add_connection_validates(api, monkeypatch, body):
    """Names are [a-z0-9-]{1,40}, URLs are http(s), and unknown fields are refused."""
    server(monkeypatch, None)
    resp = api.post("/api/v1/embeddings/connections", json=body)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize(
    "base_url",
    [
        f"https://user:{CANARY}@emb.example/v1",
        f"https://{CANARY}@emb.example",
        f"https://user:{CANARY}@emb.example\u2100/v1",
        f"https://emb.example/v1?api_key={CANARY}",
        f"https://emb.example/v1#{CANARY}",
    ],
)
def test_add_connection_refuses_credentials_in_url(api, monkeypatch, caplog, base_url):
    """Responses and snapshots show base_url, so a secret in it is refused, never echoed or stored."""
    server(monkeypatch, None)
    resp = api.post(
        "/api/v1/embeddings/connections", json={**NEW, "base_url": base_url}
    )
    assert resp.status_code == 422
    [detail] = resp.json()["error"]["details"]
    assert detail["path"] == "body.base_url"
    assert "API key field" in detail["message"]
    listed = api.get("/api/v1/embeddings/connections")
    assert [c["name"] for c in listed.json()] == ["lab"]
    assert CANARY not in resp.text + caplog.text


def test_add_connection_accepts_at_sign_in_path(api, monkeypatch):
    """Only an @ before the host marks credentials; one in the path is a normal URL."""
    server(monkeypatch, None)
    body = {**NEW, "base_url": "https://emb.example/models@v1"}
    assert api.post("/api/v1/embeddings/connections", json=body).status_code == 201


def test_add_connection_name_taken(api, monkeypatch):
    """A second connection with a used name is a 409, not an overwrite."""
    server(monkeypatch, None)
    resp = api.post("/api/v1/embeddings/connections", json={**NEW, "name": "lab"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "connection_exists"


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (
            openai.APIConnectionError(request=httpx.Request("POST", "http://x")),
            "connection_unreachable",
        ),
        (api_error(openai.AuthenticationError, 401), "connection_key_rejected"),
        (api_error(openai.NotFoundError, 404), "connection_failed"),
    ],
)
def test_add_connection_probe_fails(api, monkeypatch, exc, code):
    """A failed probe is a 422 with an actionable code, and nothing is stored."""
    server(monkeypatch, exc)
    resp = api.post("/api/v1/embeddings/connections", json=NEW)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == code
    assert "sk-secret" not in resp.text
    assert [c["name"] for c in api.get("/api/v1/embeddings/connections").json()] == [
        "lab"
    ]


def test_test_connection(api, monkeypatch):
    """Test re-probes a stored connection and returns its dimension, or the probe's error."""
    server(monkeypatch, None)
    assert api.post("/api/v1/embeddings/connections/lab/test").json() == {
        "dimensions": 3
    }
    server(monkeypatch, api_error(openai.AuthenticationError, 401))
    resp = api.post("/api/v1/embeddings/connections/lab/test")
    assert resp.json()["error"]["code"] == "connection_key_rejected"
    assert api.post("/api/v1/embeddings/connections/nope/test").status_code == 404


def test_delete_connection_refused_while_in_use(api):
    """A connection an index variant uses cannot be deleted; once unused it can."""
    from tests.unit.test_local_models import add_variant

    add_variant("conn:lab")
    resp = api.delete("/api/v1/embeddings/connections/lab")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "model_in_use"
    assert (
        api.get("/api/v1/embeddings/connections").json()[0]["variants"][0]["id"] == "v1"
    )
    with session_scope(write=True) as session:
        session.execute(update(IndexVariant).values(status="purged"))
    assert api.delete("/api/v1/embeddings/connections/lab").status_code == 204
    assert api.delete("/api/v1/embeddings/connections/lab").status_code == 404
