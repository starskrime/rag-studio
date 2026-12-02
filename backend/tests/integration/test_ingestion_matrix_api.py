"""Ingestion matrix API over a migrated file DB: dry run, launch, reuse, caps and unknown cost."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.experiments import matrix
from app.main import app
from app.models import (
    ConfigVersion,
    IndexVariantDocument,
    PipelineRun,
    Prompt,
    PromptVersion,
)
from app.pipeline_config import save_version
from app.prompts import create_prompt, get_default_version_id
from app.snapshots import build_snapshot

URL = "/api/v1/knowledge-bases/kb/ingestion-matrix"
PLANNED = {"summarization_calls": 3, "embedding_inputs": 10, "text_tokens": 1000}


@pytest.fixture
def api(env, sent, monkeypatch):
    """A client with the chunk preview replaced by fixed planned counts (the preview itself is tested elsewhere)."""
    monkeypatch.setattr(
        matrix, "chunk_preview", lambda body: SimpleNamespace(planned=PLANNED)
    )
    return TestClient(app)


@pytest.fixture
def prompts(env):
    """Two search_text prompt versions: the default and a new one."""
    with session_scope(write=True) as s:
        p = create_prompt(
            s, purpose="search_text", name="Mine", description=None, template=None
        )
        mine = s.scalar(select(PromptVersion.id).where(PromptVersion.prompt_id == p.id))
        return [get_default_version_id(s, "search_text"), mine]


@pytest.fixture
def configs(env):
    """Two config versions with different summarization limits, hence different index_variant_keys."""

    def save(s):
        v = s.get(ConfigVersion, env)
        e = v.effective
        e = {**e, "summarization": {**e["summarization"], "max_output_tokens": 512}}
        return save_version(
            s, v.profile_id, effective=e, note=None, parent_revision=v.revision
        )[0].id

    return [env, write_with_retry(save)]


def body(env, prompts, configs=None, **extra):
    return {
        "document_version_ids": ["v0"],
        "search_text_prompt_version_ids": prompts,
        "config_version_ids": configs or [env],
        "dry_run": True,
        **extra,
    }


def run_count() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(PipelineRun))


def priced(env) -> str:
    """A config version with prices for the summarization and embedding models."""

    def save(s):
        v = s.get(ConfigVersion, env)
        e = v.effective
        models = {
            e["summarization"]["model"]: {"input_per_1m": 2.0, "output_per_1m": 8.0},
            e["embedding"]["model"]: {"input_per_1m": 1.0},
        }
        return save_version(
            s,
            v.profile_id,
            effective={**e, "pricing": {**e["pricing"], "models": models}},
            note=None,
            parent_revision=v.revision,
        )[0].id

    return write_with_retry(save)


def test_dry_run_plans_four_and_creates_none(api, env, prompts, configs):
    """AC1: 2 prompts x 2 configs plan four runs with keys, actions and call counts, and create no run."""
    got = api.post(URL, json=body(env, prompts, configs)).json()
    assert got["planned_runs"] == 4 and len(got["combinations"]) == 4
    assert len({c["index_variant_key"] for c in got["combinations"]}) == 4
    assert {c["action"] for c in got["combinations"]} == {"new"}
    assert {c["planned_multimodal_calls"] for c in got["combinations"]} == {3}
    assert got["estimated_cost_usd"] is None
    assert got["cost_unavailable_reason"] == "pricing_unavailable"
    assert run_count() == 0


def test_launch_reuses_ready_and_is_idempotent(
    api, env, prompts, configs, sent, add_variant
):
    """AC2: a ready combination is reused, three runs start, and a second launch starts none."""
    with session_scope() as s:
        canonical, _ = build_snapshot(
            s,
            kind="ingestion",
            config_version_id=env,
            prompt_version_ids={"search_text": prompts[0]},
            document_version_id="v0",
        )
    variant_id = add_variant(
        "iv-ready", "kb", index_variant_key=canonical["index_variant_key"]
    )
    write_with_retry(
        lambda s: s.add(
            IndexVariantDocument(
                variant_id=variant_id,
                document_version_id="v0",
                run_id="r0",
            )
        )
    )
    first = api.post(
        URL,
        json=body(env, prompts, configs, dry_run=False, acknowledge_unknown_cost=True),
    )
    assert first.status_code == 202
    actions = [r["action"] for r in first.json()["runs"]]
    assert sorted(actions) == ["new", "new", "new", "reuse_ready"]
    assert [
        r["index_variant_id"]
        for r in first.json()["runs"]
        if r["action"] == "reuse_ready"
    ] == [variant_id]
    assert run_count() == 3 and len(sent) == 3
    second = api.post(
        URL,
        json=body(env, prompts, configs, dry_run=False, acknowledge_unknown_cost=True),
    )
    assert sorted(r["action"] for r in second.json()["runs"]) == [
        "reuse_in_progress"
    ] * 3 + ["reuse_ready"]
    assert run_count() == 3 and len(sent) == 3


def test_cost_unknown_needs_ack(api, env, prompts, sent):
    """AC3: without prices the estimate is null with a reason; launch is 422 cost_unknown until acknowledged."""
    plan = api.post(URL, json=body(env, prompts[:1])).json()
    assert plan["estimated_cost_usd"] is None and plan["cost_unavailable_reason"]
    refused = api.post(URL, json=body(env, prompts[:1], dry_run=False))
    assert (refused.status_code, refused.json()["error"]["code"]) == (
        422,
        "cost_unknown",
    )
    assert run_count() == 0 and sent == []
    ok = api.post(
        URL, json=body(env, prompts[:1], dry_run=False, acknowledge_unknown_cost=True)
    )
    assert ok.status_code == 202 and run_count() == 1


def test_known_cost_is_computed_from_prices(api, env, prompts):
    """The estimate is calls x (average tokens in, max output out) plus embedding tokens at the configured prices."""
    config = priced(env)
    got = api.post(URL, json=body(env, prompts[:1], [config])).json()
    with session_scope() as s:
        out = s.get(ConfigVersion, config).effective["summarization"][
            "max_output_tokens"
        ]
    expected = (2.0 * 100 * 3 + 8.0 * out * 3 + 1.0 * 1000) / 1_000_000
    assert got["estimated_cost_usd"] == pytest.approx(expected)
    assert got["cost_unavailable_reason"] is None


def test_budget_exceeded(api, env, prompts, sent):
    """A known estimate above cost_ceiling_usd, or calls above max_llm_calls, is 422 budget_exceeded and starts nothing."""
    config = priced(env)
    for limit in ({"cost_ceiling_usd": 0.000001}, {"max_llm_calls": 1}):
        r = api.post(URL, json=body(env, prompts[:1], [config], dry_run=False, **limit))
        assert (r.status_code, r.json()["error"]["code"]) == (422, "budget_exceeded")
    assert run_count() == 0 and sent == []


def test_matrix_too_large_enqueues_nothing(
    api, env, prompts, configs, sent, monkeypatch
):
    """AC4: more combinations than the cap is 422 matrix_too_large with no run and no task."""
    monkeypatch.setattr(get_settings(), "ingestion_matrix_max_runs", 3)
    r = api.post(
        URL,
        json=body(
            env,
            prompts,
            configs,
            dry_run=False,
            acknowledge_unknown_cost=True,
        ),
    )
    assert (r.status_code, r.json()["error"]["code"]) == (422, "matrix_too_large")
    assert run_count() == 0 and sent == []


def test_partition_required_leaves_counts_unknown(env, prompts, sent):
    """Without a stored partition the planned counts are null with the reason, and the budget is unknown."""
    got = TestClient(app).post(URL, json=body(env, prompts[:1], max_llm_calls=5)).json()
    c = got["combinations"][0]
    assert c["planned_multimodal_calls"] is None
    assert got["cost_unavailable_reason"] == "partition_required"
    assert got["within_limits"] is False


def test_foreign_document_version_and_wrong_purpose(api, env, prompts):
    """A document version of another KB is 404; an answer prompt version is 422 prompt_purpose_mismatch."""
    r = api.post(URL, json={**body(env, prompts), "document_version_ids": ["nope"]})
    assert r.status_code == 404
    with session_scope() as s:
        answer = s.scalar(
            select(PromptVersion.id)
            .join(Prompt, Prompt.id == PromptVersion.prompt_id)
            .where(Prompt.purpose == "answer")
        )
    r = api.post(URL, json=body(env, [answer]))
    assert (r.status_code, r.json()["error"]["code"]) == (
        422,
        "prompt_purpose_mismatch",
    )
