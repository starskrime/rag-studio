import base64
import hashlib

import httpx
import openai
from langchain_core.embeddings import DeterministicFakeEmbedding, Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from app.config import get_settings

FAKE_MODEL = "fake-chat"
FAKE_EMBEDDING_MODEL = "fake-embedding"
FAKE_USAGE = {"input_tokens": 11, "output_tokens": 7, "total_tokens": 18}
FAIL_MARKER = "[fake-fail]"


class FakeChatModel(BaseChatModel):
    """Deterministic stand-in for ChatOpenAI; langchain-core's fakes lack bind_tools, which structured output needs."""

    model_name: str = FAKE_MODEL

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def bind_tools(self, tools, **kwargs):
        return self.bind(tools=[convert_to_openai_tool(t) for t in tools], **kwargs)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        last = next(m for m in reversed(messages) if isinstance(m, HumanMessage))
        text = (
            last.content
            if isinstance(last.content, str)
            else "\n".join(b["text"] for b in last.content if b.get("type") == "text")
        )
        if FAIL_MARKER in text:
            request = httpx.Request("POST", "https://fake.invalid/v1/chat/completions")
            raise openai.BadRequestError(
                "fake failure",
                response=httpx.Response(400, request=request),
                body=None,
            )
        if "tools" not in kwargs:
            message = AIMessage(
                content=f"fake rewrite {hashlib.sha256(text.encode()).hexdigest()[:8]}",
                usage_metadata=FAKE_USAGE,
                response_metadata={"model_name": FAKE_MODEL},
            )
            return ChatResult(generations=[ChatGeneration(message=message)])
        reply = {
            "search_text": f"fake search text {hashlib.sha256(text.encode()).hexdigest()[:8]}",
            "formula_transcriptions": [],
            "warnings": [],
        }
        name = kwargs["tools"][0]["function"]["name"]
        message = AIMessage(
            content="",
            tool_calls=[{"name": name, "args": reply, "id": "fake-call"}],
            usage_metadata=FAKE_USAGE,
            response_metadata={"model_name": FAKE_MODEL},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])


def image_block(mime: str, data: bytes, detail: str) -> dict:
    """An OpenAI image_url content block carrying the bytes as a data URL."""
    return {
        "type": "image_url",
        "image_url": {
            "url": f"data:{mime};base64,{base64.b64encode(data).decode()}",
            "detail": detail,
        },
    }


def chat_model(model: str, **params) -> BaseChatModel:
    if get_settings().rag_fake_ai:  # Settings refuses this switch outside APP_ENV=test
        return FakeChatModel()
    return ChatOpenAI(
        model=model, api_key=get_settings().openai_api_key.get_secret_value(), **params
    )


class FakeEmbeddings(DeterministicFakeEmbedding):
    """Hash-seeded vectors, stable across runs; `model` mirrors the fake- id convention."""

    model: str = FAKE_EMBEDDING_MODEL


def embedding_model(
    model: str,
    dimensions: int | None,
    *,
    batch_size: int,
    timeout_s: float,
    max_retries: int,
) -> Embeddings:
    if get_settings().rag_fake_ai:
        return FakeEmbeddings(size=dimensions or 1536)
    return OpenAIEmbeddings(
        model=model,
        dimensions=dimensions,
        chunk_size=batch_size,
        max_retries=max_retries,
        timeout=timeout_s,
        check_embedding_ctx_length=False,  # token-array input is not portable; stage batches by count
        api_key=get_settings().openai_api_key.get_secret_value(),
    )
