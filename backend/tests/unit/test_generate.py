import asyncio
from decimal import Decimal

import pytest
from langchain_core.messages import HumanMessage

from app import ai
from app.ai import FAKE_USAGE
from app.errors import ApiError
from app.prompts import SECURITY_BOUNDARIES, variable_schema_for
from app.retrieval.context import AssetRef, EvidenceItem, wrap_evidence
from app.retrieval.generate import generate_answer, message_cost
from app.retrieval.prompts import ANSWER_SEED

SNAPSHOT = {
    "prompts": {
        "answer": {
            "template": ANSWER_SEED,
            "variable_schema": variable_schema_for("answer", ANSWER_SEED),
        }
    },
    "models": {
        "generation": {
            "id": "gpt-x",
            "applied_params": {"temperature": None, "max_output_tokens": 64},
        }
    },
    "config": {
        "effective": {
            "generation": {"timeout_s": 5, "max_retries": 0},
            "retrieval": {"image_detail": "low"},
        }
    },
}


@pytest.fixture
def fake_env(monkeypatch, tmp_path):
    """Fake AI on, storage in a temp dir."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RAG_FAKE_AI", "true")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))


def _item(n: int, assets: list[AssetRef] | None = None) -> EvidenceItem:
    item = EvidenceItem(
        source_id=f"S{n}",
        chunk_id=f"c{n}",
        rank=n,
        distance=0.1,
        document={"id": "d", "filename": "p.pdf", "version_id": "v"},
        section_path=["Intro"],
        pages=[1],
        text=f"text {n}",
        table_html=None,
        content_hash="h",
        text_tokens_estimated=2,
        assets=assets or [],
    )
    item.sent_text = wrap_evidence(item)
    return item


def test_generate_answer_streams_from_rendered_prompt(fake_env, tmp_path, monkeypatch):
    """The answer call streams several deltas with usage, uses the code-owned boundary, wrapper text once, images last, no tools."""
    (tmp_path / "a.png").write_bytes(b"png")
    asset = AssetRef(
        asset_id="a", kind="figure", page=1, url="/x", path="a.png", mime="image/png"
    )
    seen = {}
    real = ai.FakeChatModel.astream

    def spy(self, messages, **kwargs):
        seen["messages"], seen["kwargs"] = messages, kwargs
        return real(self, messages, **kwargs)

    monkeypatch.setattr(ai.FakeChatModel, "astream", spy)
    deltas: list[str] = []

    async def on_delta(text: str) -> None:
        deltas.append(text)

    out = asyncio.run(
        generate_answer(
            generation_snapshot=SNAPSHOT,
            question="why?",
            history=[{"role": "user", "content": "hi"}],
            evidence=[_item(1, [asset]), _item(2)],
            on_delta=on_delta,
        )
    )
    system, human = seen["messages"]
    assert SECURITY_BOUNDARIES["answer"] in system.content
    assert "tools" not in seen["kwargs"]
    assert isinstance(human, HumanMessage)
    blocks = human.content
    assert blocks[0]["type"] == "text"
    for n in (1, 2):
        assert blocks[0]["text"].count(f'<evidence id="S{n}"') == 1
    assert sum(b.get("text", "").count("<evidence") for b in blocks[1:]) == 0
    assert [b["type"] for b in blocks[1:]] == ["text", "image_url"]
    assert len(deltas) > 1
    assert out.text == "".join(deltas)
    assert out.usage == FAKE_USAGE
    assert out.model == "gpt-x"
    assert out.ttft_ms is not None


def test_generate_answer_missing_key_is_503(monkeypatch):
    """Without a key and outside the fake the call fails fast as openai_not_configured."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with pytest.raises(ApiError) as exc:
        asyncio.run(
            generate_answer(
                generation_snapshot=SNAPSHOT, question="q", history=[], evidence=[]
            )
        )
    assert (exc.value.code, exc.value.status_code) == ("openai_not_configured", 503)


PRICING = {
    "currency": "USD",
    "models": {
        "ans": {"input_per_1m": 2.0, "output_per_1m": 8.0},
        "rw": {"input_per_1m": 1.0, "output_per_1m": 4.0},
        "emb": {"input_per_1m": 0.5, "output_per_1m": None},
    },
}
USAGE = {
    "answer": {"input_tokens": 1000, "output_tokens": 500},
    "rewrite": {"input_tokens": 200, "output_tokens": 20},
    "query_embedding": {"tokens": 10, "estimated": True},
}


def test_message_cost_sums_priced_components():
    """The total is the hand-computed sum of the components, as decimal strings."""
    cost = message_cost(PRICING, USAGE, "emb", "rw", "ans")
    assert cost["components"]["answer"]["amount"] == "0.006"
    assert cost["components"]["rewrite"]["amount"] == "0.00028"
    assert cost["components"]["query_embedding"]["amount"] == "0.000005"
    assert Decimal(cost["amount"]) == Decimal("0.006285")


def test_message_cost_unpriced_component_makes_total_null():
    """A component with usage but no price nulls the total instead of showing a partial sum."""
    cost = message_cost({**PRICING, "models": {}}, USAGE, "emb", "rw", "ans")
    assert cost["amount"] is None
    partial = {**PRICING, "models": {"ans": PRICING["models"]["ans"]}}
    assert message_cost(partial, USAGE, "emb", "rw", "ans")["amount"] is None


def test_message_cost_without_usage_is_null_not_zero():
    """No usage at all is unknown cost, never "0"."""
    assert message_cost(PRICING, {}, "emb", None, "ans")["amount"] is None
