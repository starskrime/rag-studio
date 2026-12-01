import asyncio
import json

import httpx
import openai
import pytest
from langchain_core.messages import HumanMessage
from pydantic import ValidationError

from app.ai import FAKE_USAGE, FakeChatModel, chat_model, image_block
from app.ingestion.summarize import FormulaTranscription, SearchRepresentation

STRUCTURED = {"method": "json_schema", "include_raw": True, "strict": True}


@pytest.fixture
def fake_env(monkeypatch):
    """Settings with the fake AI switch on (allowed only under APP_ENV=test)."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RAG_FAKE_AI", "true")


def _fake_call(text: str) -> dict:
    model = chat_model("gpt-x").with_structured_output(
        SearchRepresentation, **STRUCTURED
    )
    return asyncio.run(model.ainvoke([HumanMessage(text)]))


def test_chat_model_returns_fake_with_fake_prefix(fake_env):
    """AC16: the fake model answers the structured call and every id it reports starts with fake-."""
    assert isinstance(chat_model("gpt-x"), FakeChatModel)
    out = _fake_call("hello")
    assert set(out) == {"raw", "parsed", "parsing_error"}
    assert isinstance(out["parsed"], SearchRepresentation)
    assert out["raw"].response_metadata["model_name"].startswith("fake-")
    assert out["raw"].usage_metadata["input_tokens"] == 11


def test_fake_is_deterministic(fake_env):
    """The same input always yields the same search_text."""
    assert (
        _fake_call("a")["parsed"].search_text == _fake_call("a")["parsed"].search_text
    )
    assert (
        _fake_call("a")["parsed"].search_text != _fake_call("b")["parsed"].search_text
    )


def test_fake_fails_on_marker(fake_env):
    """A [fake-fail] marker gives a non-transient BadRequestError for failure scenarios."""
    with pytest.raises(openai.BadRequestError):
        _fake_call("x [fake-fail] y")


def _real_model(monkeypatch, content: str, seen: list):
    monkeypatch.setenv("OPENAI_API_KEY", "k")

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "c1", "object": "chat.completion", "created": 1,
                "model": "gpt-x-2026",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": content}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
            },
        )  # fmt: skip

    return chat_model(
        "gpt-x", timeout=5, max_retries=0, max_completion_tokens=77,
        http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    ).with_structured_output(SearchRepresentation, **STRUCTURED)  # fmt: skip


def test_real_chat_model_payload(monkeypatch):
    """The request is strict json_schema with every field required and no temperature unless given."""
    seen: list = []
    reply = {"search_text": "s", "formula_transcriptions": [], "warnings": []}
    out = asyncio.run(
        _real_model(monkeypatch, json.dumps(reply), seen).ainvoke([HumanMessage("hi")])
    )
    body = seen[0]
    assert body["max_completion_tokens"] == 77 and "temperature" not in body
    schema = body["response_format"]["json_schema"]
    assert schema["strict"] is True
    for model, node in (
        (SearchRepresentation, schema["schema"]),
        (FormulaTranscription, schema["schema"]["$defs"]["FormulaTranscription"]),
    ):
        assert node["additionalProperties"] is False
        assert node["required"] == list(model.model_fields)
    assert isinstance(out["parsed"], SearchRepresentation)
    assert out["raw"].usage_metadata["input_tokens"] == 5
    assert out["raw"].response_metadata["model_name"] == "gpt-x-2026"


def test_invalid_json_reply_raises_validation_error(monkeypatch):
    """A non-JSON reply raises ValidationError from ainvoke (not parsing_error), which the stage relies on."""
    with pytest.raises(ValidationError):
        asyncio.run(
            _real_model(monkeypatch, "not json", []).ainvoke([HumanMessage("hi")])
        )


def test_fake_chat_plain_reply_has_usage(fake_env):
    """A plain ainvoke without tools returns text and FAKE_USAGE, so rewrite can run under RAG_FAKE_AI."""
    reply = asyncio.run(chat_model("gpt-x").ainvoke([HumanMessage("hello")]))
    assert reply.content.startswith("fake rewrite ")
    assert reply.usage_metadata["total_tokens"] == FAKE_USAGE["total_tokens"]


def test_image_block_shape():
    """image_block builds the data-URL image_url block with detail."""
    assert image_block("image/png", b"\x01", "low") == {
        "type": "image_url",
        "image_url": {"url": "data:image/png;base64,AQ==", "detail": "low"},
    }
