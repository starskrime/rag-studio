import pytest
from langchain_openai import OpenAIEmbeddings

from app.ai import FakeEmbeddings, embedding_model

ARGS = {"batch_size": 10, "timeout_s": 5, "max_retries": 0}


@pytest.fixture
def fake_env(monkeypatch):
    """Settings with the fake AI switch on (allowed only under APP_ENV=test)."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RAG_FAKE_AI", "true")


def test_embedding_model_returns_fake_with_fake_prefix(fake_env):
    """The fake embedder is deterministic, honours dimensions and reports a fake- model id."""
    model = embedding_model("text-embedding-3-small", None, **ARGS)
    assert isinstance(model, FakeEmbeddings)
    assert model.model == "fake-embedding"
    vector = model.embed_documents(["a"])[0]
    assert len(vector) == 1536
    assert vector == model.embed_documents(["a"])[0]
    assert len(embedding_model("m", 64, **ARGS).embed_documents(["a"])[0]) == 64


def test_openai_embeddings_arguments(monkeypatch):
    """The real embedder gets the stage's batching, retry and timeout settings and no tiktoken pre-splitting."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RAG_FAKE_AI", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-dummy")
    model = embedding_model("text-embedding-3-small", 256, **ARGS)
    assert isinstance(model, OpenAIEmbeddings)
    assert (model.model, model.dimensions, model.chunk_size) == (
        "text-embedding-3-small",
        256,
        10,
    )
    assert (model.max_retries, model.request_timeout) == (0, 5)
    assert model.check_embedding_ctx_length is False
