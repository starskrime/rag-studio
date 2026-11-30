"""Scripted model replies shared by the unit and integration summarize tests."""

import asyncio

import httpx
from langchain_core.messages import AIMessage

from app.ingestion.summarize import SearchRepresentation

REQUEST = httpx.Request("POST", "https://x.invalid/v1/chat/completions")


def api_error(cls, status, body=None):
    return cls(
        "boom sk-secret***", response=httpx.Response(status, request=REQUEST), body=body
    )


def good(text="found text", **parsed):
    out = {"search_text": text, "formula_transcriptions": [], "warnings": [], **parsed}
    raw = AIMessage(
        content="",
        usage_metadata={
            "input_tokens": 1000,
            "output_tokens": 500,
            "total_tokens": 1500,
        },
        response_metadata={"model_name": "gpt-x-2026"},
    )
    return {"raw": raw, "parsed": SearchRepresentation(**out), "parsing_error": None}


class Stub:
    """Scripted structured runnable: pops outcomes, counts calls and in-flight calls."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.inflight = self.peak = 0

    async def ainvoke(self, messages):
        self.calls.append(messages)
        self.inflight += 1
        self.peak = max(self.peak, self.inflight)
        await asyncio.sleep(0.01)
        self.inflight -= 1
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome
