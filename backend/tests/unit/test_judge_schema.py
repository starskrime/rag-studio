"""The judge's structured-output schema and the fake provider's judge branch (no network)."""

import asyncio

import pytest
from langchain_core.messages import HumanMessage
from openai.lib._pydantic import (
    to_strict_json_schema,
)  # the SDK's strict conversion; a rename fails loudly at the pin
from pydantic import ValidationError

from app.ai import chat_model
from app.evaluation.judge import JudgeResult

STRUCTURED = {"method": "json_schema", "include_raw": True, "strict": True}
PROMPT = "Question:\nQ?\nCriteria:\n1. a\n2. b\nCandidate answer:\nx\nEvidence:\n"


def reply(text: str) -> dict:
    model = chat_model("gpt-x").with_structured_output(JudgeResult, **STRUCTURED)
    return asyncio.run(model.ainvoke([HumanMessage(text)]))


@pytest.fixture(autouse=True)
def fake_env(monkeypatch):
    """Fake AI switch on (allowed only under APP_ENV=test)."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RAG_FAKE_AI", "true")


def test_schema_is_strict_compatible():
    """OpenAI strict mode needs every property required, additionalProperties false and no defaults or bounds."""
    body = to_strict_json_schema(JudgeResult)
    assert body["additionalProperties"] is False
    assert set(body["required"]) == set(body["properties"])
    assert not {"default", "minimum", "maximum"} & {
        k for p in body["properties"].values() for k in p
    }


def test_out_of_range_score_rejected():
    """A score outside 0..2 is not a valid judgment."""
    ok = JudgeResult(
        criteria_met=[True], correctness=2, faithfulness=0,
        unsupported_claims=[], abstained=False, rationale="r",
    )  # fmt: skip
    with pytest.raises(ValidationError):
        JudgeResult(**{**ok.model_dump(), "correctness": 3})


def test_fake_judge_branch_matches_criteria_count():
    """The fake returns a parsable JudgeResult with one criteria_met entry per numbered criterion, deterministically."""
    out = reply(PROMPT)
    assert len(out["parsed"].criteria_met) == 2
    assert out["parsed"] == reply(PROMPT)["parsed"]
    assert out["raw"].response_metadata["model_name"].startswith("fake-")


def test_fake_judge_markers():
    """The invalid marker breaks the criteria length and the refuse marker drops the structured call."""
    assert len(reply(PROMPT + "[fake-judge-invalid]")["parsed"].criteria_met) == 3
    assert reply(PROMPT + "[fake-judge-refuse]")["parsed"] is None
