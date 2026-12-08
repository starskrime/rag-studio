"""Embedding connections: a user-hosted OpenAI-compatible server stored as conn:<name>."""

import json

import openai
import pytest
from langchain_openai import OpenAIEmbeddings

from app.ai import connection_error, embedding_model
from app.config import get_settings
from app.db import get_engine, session_scope
from app.models import Base, EmbeddingConnection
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


@pytest.mark.parametrize(
    ("exc", "message"),
    [
        (
            api_error(openai.AuthenticationError, 401),
            "embedding connection rejected the key",
        ),
        (
            api_error(openai.PermissionDeniedError, 403),
            "embedding connection rejected the key",
        ),
        (
            api_error(openai.NotFoundError, 404),
            "embedding connection returned HTTP 404",
        ),
        (ValueError("not http"), None),
    ],
)
def test_connection_error_messages(exc, message):
    """Server failures become an actionable message that never echoes the server's body."""
    assert connection_error(exc) == message
