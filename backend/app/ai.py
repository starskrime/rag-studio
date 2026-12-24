import base64
import hashlib
import re
import time

import httpx
import openai
from langchain_core.embeddings import DeterministicFakeEmbedding, Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from app.config import get_settings
from app.db import session_scope
from app.local_models import model_dir
from app.models import EmbeddingConnection

# How the answer prompt asks a model to refuse. Never shown or stored: generate_answer turns it
# into the fixed abstain text.
NO_ANSWER = "[NO_ANSWER]"

FAKE_MODEL = "fake-chat"
FAKE_EMBEDDING_MODEL = "fake-embedding"
FAKE_USAGE = {"input_tokens": 11, "output_tokens": 7, "total_tokens": 18}
FAIL_MARKER = "[fake-fail]"
FAIL_ONCE_MARKER = "[fake-fail-once]"
SLOW_MARKER = "[fake-slow]"
CITE_UNKNOWN_MARKER = "[fake-cite-unknown]"
MARKDOWN_MARKER = "[fake-markdown]"
REFUSE_MARKER = "[fake-refuse]"
JUDGE_INVALID_MARKER = "[fake-judge-invalid]"  # criteria_met of the wrong length
JUDGE_REFUSE_MARKER = "[fake-judge-refuse]"  # a reply without the structured call
JUDGE_FAIL_ONCE_MARKER = "[fake-judge-fail-once]"
_failed_once: set[str] = (
    set()
)  # text hashes that already failed once under FAIL_ONCE_MARKER


def _bad_request() -> openai.BadRequestError:
    request = httpx.Request("POST", "https://fake.invalid/v1/chat/completions")
    return openai.BadRequestError(
        "fake failure", response=httpx.Response(400, request=request), body=None
    )


def _judge_reply(text: str) -> dict:
    """A JudgeResult for the judge prompt: one criteria_met per numbered line, scores from the text hash."""
    digest = hashlib.sha256(text.encode()).digest()
    criteria = re.search(r"Criteria:\n(.*?)\nCandidate answer:", text, re.DOTALL)
    n = len(re.findall(r"^\d+\. ", criteria[1], re.MULTILINE)) if criteria else 0
    return {
        "criteria_met": [True] * (n + 1 if JUDGE_INVALID_MARKER in text else n),
        "correctness": digest[0] % 3,
        "faithfulness": digest[1] % 3,
        "unsupported_claims": [],
        "abstained": False,
        "rationale": f"fake rationale {digest.hex()[:8]}",
    }


class FakeChatModel(BaseChatModel):
    """Deterministic stand-in for ChatOpenAI; langchain-core's fakes lack bind_tools, which structured output needs."""

    model_name: str = FAKE_MODEL

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def bind_tools(self, tools, **kwargs):
        return self.bind(tools=[convert_to_openai_tool(t) for t in tools], **kwargs)

    @staticmethod
    def _last_text(messages) -> str:
        last = next(m for m in reversed(messages) if isinstance(m, HumanMessage))
        return (
            last.content
            if isinstance(last.content, str)
            else "\n".join(b["text"] for b in last.content if b.get("type") == "text")
        )

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        text = self._last_text(messages)
        if FAIL_MARKER in text:
            raise _bad_request()
        if CITE_UNKNOWN_MARKER in text:
            answer = "Scaled attention is softmax(QK^T/sqrt(d)) V [S1] and also [S9]."
        elif REFUSE_MARKER in text:
            answer = f"{NO_ANSWER} see [S1]"
        elif MARKDOWN_MARKER in text:
            answer = (
                "Results:\n\n| term | meaning |\n|---|---|\n| $a_i$ | a score |\n\n"
                "$$x^2$$\n\nSee [S1]."
            )
        else:
            answer = f"fake rewrite {hashlib.sha256(text.encode()).hexdigest()[:8]}"
        digest = hashlib.sha256(text.encode()).hexdigest()
        for n, word in enumerate(re.findall(r"\S+\s*", answer)):
            if SLOW_MARKER in text:
                time.sleep(0.15)
            if n == 2 and FAIL_ONCE_MARKER in text and digest not in _failed_once:
                _failed_once.add(digest)
                raise _bad_request()
            yield ChatGenerationChunk(message=AIMessageChunk(content=word))
        # Usage on the last chunk only, like OpenAI with stream_usage.
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                content="",
                usage_metadata=FAKE_USAGE,
                response_metadata={"model_name": FAKE_MODEL},
            )
        )

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        text = self._last_text(messages)
        if FAIL_MARKER in text:
            raise _bad_request()
        if "tools" not in kwargs:
            message = AIMessage(
                content=f"fake rewrite {hashlib.sha256(text.encode()).hexdigest()[:8]}",
                usage_metadata=FAKE_USAGE,
                response_metadata={"model_name": FAKE_MODEL},
            )
            return ChatResult(generations=[ChatGeneration(message=message)])
        name = kwargs["tools"][0]["function"]["name"]
        digest = hashlib.sha256(text.encode()).hexdigest()
        if name == "JudgeResult":
            if JUDGE_FAIL_ONCE_MARKER in text and digest not in _failed_once:
                _failed_once.add(digest)
                raise _bad_request()
            reply = _judge_reply(text)
        else:
            reply = {
                "search_text": f"fake search text {digest[:8]}",
                "formula_transcriptions": [],
                "warnings": [],
            }
        message = AIMessage(
            content="",
            tool_calls=[]
            if JUDGE_REFUSE_MARKER in text
            else [{"name": name, "args": reply, "id": "fake-call"}],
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
    connection: EmbeddingConnection | None = None,
) -> Embeddings:
    """One OpenAI-API client for OpenAI, the local llama.cpp router (hf:) and stored connections (conn:)."""
    settings = get_settings()
    if settings.rag_fake_ai:
        return FakeEmbeddings(size=dimensions or 1536)
    base_url, api_key = None, settings.openai_api_key.get_secret_value()
    if model.startswith("conn:"):
        if connection is None:
            with session_scope() as session:
                connection = session.get(
                    EmbeddingConnection, model.removeprefix("conn:")
                )
            if connection is None:
                raise LookupError(f"embedding connection {model} no longer exists")
        # The openai SDK refuses an empty key; a keyless server ignores the placeholder.
        base_url, api_key, model, dimensions = (
            connection.base_url,
            connection.api_key or "none",
            connection.model,
            None,
        )
    elif model.startswith(
        "hf:"
    ):  # the llama.cpp router serves the OpenAI embeddings API
        repo_id, sha7 = model.removeprefix("hf:").rsplit("@", 1)
        base_url, api_key, model, dimensions = (
            f"{settings.local_embeddings_url}/v1",
            "local",
            model_dir(repo_id, sha7).name,
            None,
        )
    return OpenAIEmbeddings(
        model=model,
        dimensions=dimensions,
        chunk_size=batch_size,
        max_retries=max_retries,
        timeout=timeout_s,
        check_embedding_ctx_length=False,  # token-array input is not portable; stage batches by count
        base_url=base_url,
        api_key=api_key,
    )


def connection_error(exc: Exception) -> tuple[str, str] | None:
    """An actionable (code, message) for a failed connection call; never echoes the server's body."""
    if isinstance(exc, openai.APIConnectionError):
        return (
            "connection_unreachable",
            "The embedding server did not answer. Check the URL and that it is running.",
        )
    if isinstance(exc, openai.APIStatusError):
        if exc.status_code in (401, 403):
            return (
                "connection_key_rejected",
                "The embedding server rejected the key. Check the secret key.",
            )
        return (
            "connection_failed",
            f"The embedding server returned HTTP {exc.status_code}. Check the model name and URL.",
        )
    return None
