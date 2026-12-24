"""Pure answer generation: render the pinned answer prompt, stream the model, parse citation markers. No DB access."""

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from decimal import Decimal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from app.ai import NO_ANSWER, chat_model
from app.config import get_settings
from app.errors import ApiError
from app.pipeline_config import estimate_cost
from app.prompts import render
from app.retrieval.context import EvidenceItem, build_evidence_content

MARKER = re.compile(r"\[(S\d+(?:\s*,\s*S\d+)*)\]")
CODE_SPAN = re.compile(r"`[^`]*`")
ABSTAIN_TEXT = "I could not find evidence in this knowledge base to answer that."


class Generated(BaseModel):
    text: str
    usage: dict | None
    model: str
    ttft_ms: int | None
    generation_ms: int
    refused: bool = False


def parse_citations(
    text: str, source_ids: set[str]
) -> tuple[dict[str, list[tuple[int, int]]], list[dict]]:
    """Valid ids with the spans of their markers, and a warning per id that is not a selected source."""
    code = [m.span() for m in CODE_SPAN.finditer(text)]
    spans: dict[str, list[tuple[int, int]]] = {}
    for m in MARKER.finditer(text):
        if any(a <= m.start() < b for a, b in code):
            continue
        for source_id in re.split(r"\s*,\s*", m[1]):
            spans.setdefault(source_id, []).append(m.span())
    valid = {k: v for k, v in spans.items() if k in source_ids}
    warnings = [
        {"source_id": k, "code": "unknown_source_id", "marker_spans": v}
        for k, v in spans.items()
        if k not in source_ids
    ]
    return valid, warnings


def message_cost(
    pricing: dict,
    usage: dict,
    embedding_model: str,
    rewrite_model: str | None,
    answer_model: str,
) -> dict:
    """Cost per component that has usage; any unpriced one makes the total null, never a partial sum."""
    embedding = usage.get("query_embedding")
    parts = {
        "answer": (answer_model, usage.get("answer")),
        "rewrite": (rewrite_model, usage.get("rewrite")),
        "query_embedding": (
            embedding_model,
            {"input_tokens": embedding["tokens"]} if embedding else None,
        ),
    }
    components: dict[str, dict] = {}
    for name, (model, used) in parts.items():
        if not used:
            continue
        cost = estimate_cost(
            pricing, model, used["input_tokens"], used.get("output_tokens", 0)
        )
        components[name] = {
            "model": model,
            "amount": None if cost is None else str(cost),
        }
    unpriced = not components or any(c["amount"] is None for c in components.values())
    return {
        "currency": pricing["currency"],
        "components": components,
        "amount": None
        if unpriced
        else str(sum(Decimal(c["amount"]) for c in components.values())),
    }


async def generate_answer(
    *,
    generation_snapshot: dict,
    question: str,
    history: list[dict],
    evidence: list[EvidenceItem],
    on_delta: Callable[[str], Awaitable[None]] | None = None,
) -> Generated:
    """Stream one answer from original evidence; images follow the rendered text in the same user message."""
    settings = get_settings()
    if not settings.rag_fake_ai and not settings.openai_api_key.get_secret_value():
        raise ApiError(
            "openai_not_configured", "OPENAI_API_KEY is not configured.", 503
        )
    rendered = render(
        {**generation_snapshot["prompts"]["answer"], "purpose": "answer"},
        {
            "question": question,
            "evidence_text": "\n\n".join(item.sent_text for item in evidence),
            "history": "\n".join(f"{m['role']}: {m['content']}" for m in history),
        },
    )
    config = generation_snapshot["config"]["effective"]
    wrappers = {item.sent_text for item in evidence}
    blocks = [
        b
        for b in await asyncio.to_thread(
            build_evidence_content, evidence, config["retrieval"]["image_detail"]
        )
        if b["type"] != "text" or b["text"] not in wrappers
    ]
    model = generation_snapshot["models"]["generation"]
    params = model["applied_params"]
    llm = chat_model(
        model["id"],
        timeout=config["generation"]["timeout_s"],
        max_retries=config["generation"]["max_retries"],
        stream_usage=True,
        max_completion_tokens=params["max_output_tokens"],
        **(
            {}
            if params["temperature"] is None
            else {"temperature": params["temperature"]}
        ),
    )
    messages = [
        SystemMessage(rendered["system"]),
        HumanMessage([{"type": "text", "text": rendered["user"]}, *blocks]),
    ]
    started = time.perf_counter()
    first = None
    aggregate = None
    text = ""  # what the caller has been given
    pending = ""  # received, but may still be the refusal token
    refused = False

    async def emit(ready: str) -> None:
        nonlocal text
        text += ready
        if ready and on_delta:
            await on_delta(ready)

    async for chunk in llm.astream(messages):
        if chunk.text and first is None:
            first = time.perf_counter()
        aggregate = chunk if aggregate is None else aggregate + chunk
        if refused:
            continue  # read to the end: the usage arrives last
        pending += chunk.text
        if not text and pending.lstrip().startswith(NO_ANSWER):
            refused = True
            continue
        # Only a leading token refuses. A later one, such as document text the
        # model repeats, must not discard a cited answer, so it is just dropped.
        pending = pending.replace(NO_ANSWER, "")
        held = next(
            (
                n
                for n in range(len(NO_ANSWER) - 1, 0, -1)
                if pending.endswith(NO_ANSWER[:n])
            ),
            0,
        )
        ready = pending[: len(pending) - held]
        if text or ready.strip():
            await emit(ready)
            pending = pending[len(ready) :]
    await emit(ABSTAIN_TEXT if refused else pending)
    ended = time.perf_counter()
    return Generated(
        text=text,
        usage=aggregate.usage_metadata if aggregate else None,
        model=model["id"],
        ttft_ms=None if first is None else round((first - started) * 1000),
        generation_ms=round((ended - started) * 1000),
        refused=refused,
    )
