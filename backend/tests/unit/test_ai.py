import asyncio
import json
from functools import reduce
from operator import add

import httpx
import openai
import pytest
from langchain_core.messages import AIMessageChunk, HumanMessage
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


def _stream(text: str) -> list[AIMessageChunk]:
    async def run():
        return [c async for c in FakeChatModel().astream([HumanMessage(text)])]

    return asyncio.run(run())


def test_fake_streams_words_with_usage_on_the_last_chunk_only():
    """The fake streams several deltas and, like OpenAI, sends usage on one chunk only."""
    chunks = _stream("question")
    assert len(chunks) > 2
    assert [c.usage_metadata for c in chunks].count(None) == len(chunks) - 1
    total = reduce(add, chunks)
    assert total.usage_metadata == FAKE_USAGE
    assert total.text == "".join(c.text for c in chunks)


def test_fake_fail_once_fails_the_first_stream_only():
    """[fake-fail-once] raises mid-stream the first time for a text and succeeds on the retry."""
    with pytest.raises(openai.BadRequestError):
        _stream("[fake-fail-once] retry me")
    assert (
        reduce(add, _stream("[fake-fail-once] retry me")).usage_metadata == FAKE_USAGE
    )


def test_fake_markers_shape_the_answer():
    """The cite-unknown and markdown markers produce an unknown [S9], a GFM table and display math."""
    assert "[S9]" in reduce(add, _stream("[fake-cite-unknown]")).text
    markdown = reduce(add, _stream("[fake-markdown]")).text
    assert "|---|" in markdown and "$$" in markdown and "[S1]" in markdown


def test_reasoning_blocks_are_not_part_of_chunk_text():
    """Chunk .text keeps only text blocks, so a reasoning summary never reaches the answer."""
    chunk = AIMessageChunk(
        content=[{"type": "reasoning", "summary": []}, {"type": "text", "text": "hi"}]
    )
    assert chunk.text == "hi"
