import asyncio
import json

import httpx
import openai
import pytest
from langchain_core.exceptions import ModelRefusalError, OutputParserException
from langchain_openai import ChatOpenAI
from pydantic import ValidationError

from app.config import get_settings
from app.ingestion import summarize
from app.ingestion.pipeline import StageError
from app.ingestion.prompts import SEED
from app.ingestion.summarize import (
    SCHEMA_VERSION,
    ChunkError,
    SearchRepresentation,
    build_job,
    failure_values,
    run_jobs,
    skip_values,
    summarize_one,
)
from app.models import Artifact, Chunk
from app.pipeline_config import estimate_cost
from app.prompts import render, variable_schema_for
from tests.fakes import REQUEST, Stub, api_error, good

COMBOS = [
    ("image",),
    ("formula",),
    ("table",),
    ("text", "image"),
    ("text", "table"),
    ("text", "formula"),
    ("image", "table"),
    ("table", "formula"),
    ("image", "formula"),
    ("image", "table", "formula"),
    ("text", "image", "table", "formula"),
]
KIND = {"image": "image", "table": "table_image", "formula": "formula_crop"}
SECRET_DOC_TEXT = "DOC-BODY-7731"


def snapshot(**over) -> dict:
    snap = {
        "prompts": {
            "search_text": {
                "prompt_id": "p1",
                "version_id": "v1",
                "hash": "h1",
                "template": SEED,
                "variable_schema": variable_schema_for("search_text", SEED),
            }
        },
        "models": {
            "summarization": {
                "id": "gpt-x",
                "applied_params": {
                    "temperature": None,
                    "max_output_tokens": 512,
                    "image_detail": "low",
                    "max_images_per_chunk": 4,
                },
            }
        },
        "config": {
            "effective": {
                "summarization": {
                    "concurrency": 3,
                    "timeout_s": 5,
                    "max_retries": 1,
                    "include_table_image": True,
                    "prefix_section_title": False,
                }
            }
        },
        "pricing": {
            "currency": "USD",
            "models": {"gpt-x": {"input_per_1m": 2.0, "output_per_1m": 8.0}},
        },
        "diagnostic": None,
    }
    for path, value in over.items():
        *parents, leaf = path.split("__")
        node = snap
        for key in parents:
            node = node[key]
        node[leaf] = value
    return snap


def cfg_of(snap: dict) -> dict:
    return snap["config"]["effective"]["summarization"]


def make_chunk(modalities=("text",), **over) -> tuple[Chunk, dict]:
    refs = [
        {"artifact_id": f"a-{k}", "kind": KIND[k], "sha256": f"sha-{k}", "role": "own"}
        for k in modalities
        if k in KIND
    ]
    chunk = Chunk(
        id="c1",
        ordinal=0,
        section_title="Intro",
        section_path=["Doc", "Intro"],
        original_text=SECRET_DOC_TEXT if "text" in modalities else "",
        table_html="<table/>" if "table" in modalities else None,
        asset_refs=refs,
        content_hash="ch1",
        modalities=list(modalities),
        summarization_required=modalities != ("text",),
        classification={"uncertain": False},
        status="classified",
    )
    for name, value in over.items():
        setattr(chunk, name, value)
    artifacts = {
        r["artifact_id"]: Artifact(
            id=r["artifact_id"],
            kind=r["kind"],
            relative_path=f"{r['artifact_id']}.png",
            mime="image/png",
            sha256=r["sha256"],
            width_px=10,
            height_px=20,
            page_number=2,
        )
        for r in refs
    }
    return chunk, artifacts


def job_for(modalities=("image",), snap=None, **chunk_over) -> dict:
    snap = snap or snapshot()
    chunk, artifacts = make_chunk(modalities, **chunk_over)
    return build_job(chunk, artifacts, snap)


# ---- Task 3: skip rules, messages, cache key


def test_text_only_row_has_no_call_and_original_text():
    """AC1: a text-only chunk gets its original text and no AI fields."""
    chunk, _ = make_chunk(("text",))
    values = skip_values(chunk, cfg_of(snapshot()), None)
    assert values == {
        "status": "skipped",
        "skip_reason": "text_only",
        "representation_type": "original_text",
        "search_text": SECRET_DOC_TEXT,
    }


def test_text_only_zero_calls_under_two_prompt_versions():
    """AC2: the skip decision takes no prompt, so another prompt version cannot change it."""
    chunk, _ = make_chunk(("text",))
    other = snapshot(prompts__search_text__version_id="v2")
    other["prompts"]["search_text"]["template"] = {"system": "x", "user": "y"}
    assert skip_values(chunk, cfg_of(snapshot()), None) == skip_values(
        chunk, cfg_of(other), other["diagnostic"]
    )


@pytest.mark.parametrize(
    ("prefix", "title", "expected"),
    [
        (True, "Intro", f"Intro\n{SECRET_DOC_TEXT}"),
        (True, None, SECRET_DOC_TEXT),
        (False, "Intro", SECRET_DOC_TEXT),
    ],
)
def test_prefix_section_title_option(prefix, title, expected):
    """The title is prefixed only when the option is on and a title exists."""
    chunk, _ = make_chunk(("text",))
    chunk.section_title = title
    cfg = {**cfg_of(snapshot()), "prefix_section_title": prefix}
    assert skip_values(chunk, cfg, None)["search_text"] == expected


def test_empty_chunk_is_skipped_empty():
    """An empty chunk is skipped with reason empty and no search text."""
    chunk, _ = make_chunk(("text",))
    chunk.status = "skipped"
    values = skip_values(chunk, cfg_of(snapshot()), None)
    assert values["skip_reason"] == "empty"
    assert values["search_text"] is None


def test_diagnostic_snapshot_skips_every_multimodal_chunk():
    """AC15: raw_text_only keeps original text, or nothing when blank, and never builds a job."""
    cfg = cfg_of(snapshot())
    with_text, _ = make_chunk(("text", "image"))
    blank, _ = make_chunk(("image",))
    text_only, _ = make_chunk(("text",))
    a = skip_values(with_text, cfg, "raw_text_only")
    b = skip_values(blank, cfg, "raw_text_only")
    assert (a["skip_reason"], a["search_text"]) == (
        "diagnostic_raw_text",
        SECRET_DOC_TEXT,
    )
    assert (b["skip_reason"], b["search_text"]) == ("diagnostic_no_text", None)
    assert skip_values(text_only, cfg, "raw_text_only")["skip_reason"] == "text_only"


@pytest.mark.parametrize("modalities", COMBOS, ids="+".join)
def test_every_modality_combination_builds_one_job(modalities):
    """AC3: every multimodal combination needs a call and builds a job with its images."""
    chunk, artifacts = make_chunk(modalities)
    assert skip_values(chunk, cfg_of(snapshot()), None) is None
    job = build_job(chunk, artifacts, snapshot())
    assert job["system"]
    assert job["user"]
    assert len(job["ai_input"]["images"]) == len(artifacts) == len(job["files"])


def test_messages_separate_trusted_system_and_delimited_user_block():
    """AC4: the system message is the trusted prompt and the document text is only in the user text."""
    snap = snapshot()
    job = job_for(("text", "image", "table"), snap)
    prompt = {**snap["prompts"]["search_text"], "purpose": "search_text"}
    rendered_system = render(
        prompt,
        {"section_path": "", "original_text": "", "table_html": "", "asset_labels": ""},
    )["system"]
    assert job["system"] == rendered_system
    assert SECRET_DOC_TEXT not in job["system"]
    assert SECRET_DOC_TEXT in job["user"]
    assert {i["detail"] for i in job["ai_input"]["images"]} == {"low"}
    assert "Doc > Intro" in job["user"]


def test_table_crop_dropped_when_option_off():
    """include_table_image false leaves the table crop out of the call."""
    snap = snapshot(config__effective__summarization__include_table_image=False)
    job = job_for(("text", "table", "image"), snap)
    assert [f[0] for f in job["files"]] == ["a-image.png"]


def test_ai_input_has_ids_and_hashes_no_base64():
    """AC4: the stored input names images by id and hash, never by bytes."""
    job = job_for(("image", "formula"))
    assert job["ai_input"]["images"][0] == {
        "artifact_id": "a-image",
        "sha256": "sha-image",
        "mime": "image/png",
        "width_px": 10,
        "height_px": 20,
        "detail": "low",
    }
    assert "base64" not in json.dumps(job["ai_input"])


def test_too_many_assets_fails_without_call():
    """AC11: more assets than the limit is a chunk error naming the option, not a silent drop."""
    snap = snapshot(models__summarization__applied_params__max_images_per_chunk=1)
    with pytest.raises(ChunkError) as err:
        job_for(("image", "formula"), snap)
    assert err.value.code == "too_many_assets"
    assert "summarization.max_images_per_chunk" in str(err.value)


def test_undeclared_placeholder_fails_before_any_call():
    """AC12: a placeholder outside the schema stops the stage naming it."""
    snap = snapshot()
    snap["prompts"]["search_text"]["template"] = {
        **SEED,
        "user": SEED["user"] + "{{foo}}",
    }
    with pytest.raises(StageError, match="foo"):
        job_for(("image",), snap)


def test_cache_key_changes_with_each_input(monkeypatch):
    """AC9: every input of the call changes the key; timeouts, retries and concurrency do not."""
    base = job_for(("text", "image"))["cache_key"]
    assert job_for(("text", "image"))["cache_key"] == base
    changed = [
        job_for(("text", "image"), content_hash="other"),
        job_for(("text", "image"), original_text="other text"),
        job_for(("text", "image"), snapshot(models__summarization__id="gpt-y")),
        job_for(
            ("text", "image"),
            snapshot(models__summarization__applied_params__temperature=0.2),
        ),
        job_for(
            ("text", "image"),
            snapshot(models__summarization__applied_params__image_detail="high"),
        ),
        job_for(
            ("text", "image"),
            snapshot(models__summarization__applied_params__max_output_tokens=9),
        ),
        job_for(("text", "image"), snapshot(prompts__search_text__version_id="v2")),
        job_for(("text", "image"), snapshot(prompts__search_text__hash="h2")),
    ]
    monkeypatch.setattr(summarize, "SCHEMA_VERSION", SCHEMA_VERSION + 1)
    changed.append(job_for(("text", "image")))
    monkeypatch.setattr(summarize, "SCHEMA_VERSION", SCHEMA_VERSION)
    chunk, artifacts = make_chunk(("text", "image"))
    artifacts["a-image"].sha256 = "other-sha"
    chunk.asset_refs = [{**chunk.asset_refs[0], "sha256": "other-sha"}]
    changed.append(build_job(chunk, artifacts, snapshot()))
    keys = {j["cache_key"] for j in changed}
    assert base not in keys
    assert len(keys) == len(changed)
    for option, value in (("timeout_s", 99), ("max_retries", 5), ("concurrency", 9)):
        same = job_for(
            ("text", "image"),
            snapshot(**{f"config__effective__summarization__{option}": value}),
        )
        assert same["cache_key"] == base


def test_failure_message_has_no_key_material_and_is_capped():
    """Stored error text never carries an API key prefix and is at most 300 characters."""
    key = failure_values(ChunkError("empty_output", "bad key sk-abc***XYZ"))["message"]
    assert "sk-" not in key
    assert len(failure_values(ChunkError("empty_output", "x" * 1000))["message"]) == 300


# ---- Task 4: calling, retry, concurrency, usage and cost (stub model, no network)


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch, tmp_path):
    """Retries do not sleep and stored asset paths resolve under tmp_path."""
    monkeypatch.setattr(summarize, "backoff_delay", lambda n, base, cap: 0)
    monkeypatch.setattr(summarize, "safe_path", lambda rel: tmp_path / rel)
    for name in ("a-image", "a-table", "a-formula"):
        (tmp_path / f"{name}.png").write_bytes(b"\x89PNG")


def run_one(job, llm, snap=None):
    snap = snap or snapshot()
    return asyncio.run(summarize_one(job, llm, cfg_of(snap), snap))


@pytest.mark.parametrize("modalities", COMBOS, ids="+".join)
def test_every_modality_combination_makes_exactly_one_call(modalities):
    """AC3: each multimodal combination costs one call and ends as ai_search_text."""
    llm = Stub(good())
    values = run_one(job_for(modalities), llm)
    assert len(llm.calls) == 1
    assert (values["status"], values["representation_type"]) == (
        "completed",
        "ai_search_text",
    )


def test_call_messages_carry_system_text_and_one_image_block_per_image():
    """AC4: the model gets a system message, a user text block and one image_url block per image."""
    llm = Stub(good())
    job = job_for(("text", "image", "formula"))
    run_one(job, llm)
    system, human = llm.calls[0]
    assert system.content == job["system"]
    blocks = human.content
    assert blocks[0] == {"type": "text", "text": job["user"]}
    images = blocks[1:]
    assert len(images) == 2
    assert all(
        b["type"] == "image_url" and b["image_url"]["detail"] == "low" for b in images
    )
    assert images[0]["image_url"]["url"].startswith("data:image/png;base64,")


def test_completed_row_stores_model_usage_cost_warnings_formulas():
    """AC5: a completed row keeps model ids, usage, cost, warnings and formulas apart from search_text."""
    snap = snapshot()
    formula = {"source_id": "a-formula", "latex": "x^2", "confidence_note": ""}
    llm = Stub(good(formula_transcriptions=[formula], warnings=["blurry"]))
    job = job_for(("image", "formula"), snap)
    values = run_one(job, llm, snap)
    assert values["model"] == "gpt-x"
    assert values["provider_model"] == "gpt-x-2026"
    assert (values["prompt_version_id"], values["prompt_hash"]) == ("v1", "h1")
    assert values["schema_version"] == SCHEMA_VERSION
    assert values["ai_output"]["parsed"]["search_text"] == "found text"
    assert values["formula_transcriptions"] == [formula]
    assert values["warnings"] == ["blurry"]
    assert values["usage"]["input_tokens"] == 1000
    assert values["usage"]["total_tokens"] == 1500
    assert values["duration_ms"] >= 0
    assert values["cost"] == float(estimate_cost(snap["pricing"], "gpt-x", 1000, 500))
    assert values["cache_key"] == job["cache_key"]
    assert values["attempt"] == 1
    assert values["ai_input"] == job["ai_input"]


def test_cost_is_null_without_pricing():
    """AC5: no price means cost None, never 0, while tokens are still stored."""
    snap = snapshot(pricing__models={})
    values = run_one(job_for(("image",), snap), Stub(good()), snap)
    assert values["cost"] is None
    assert values["usage"]["total_tokens"] == 1500


def test_transient_then_success_is_attempt_two():
    """AC6: a rate limit followed by success is a completed row on attempt 2."""
    llm = Stub(api_error(openai.RateLimitError, 429), good())
    values = run_one(job_for(("image",)), llm)
    assert (values["status"], values["attempt"], len(llm.calls)) == ("completed", 2, 2)


def test_persistent_timeout_fails_with_no_search_text():
    """AC6: repeated timeouts end failed with code timeout and no substituted text."""
    llm = Stub(openai.APITimeoutError(request=REQUEST))
    values = run_one(job_for(("image",)), llm)
    assert len(llm.calls) == 2
    assert values["status"] == "failed"
    assert values["error"]["code"] == "timeout"
    assert values["search_text"] is None
    assert values["attempt"] == 2
    assert values["ai_input"]


def test_rate_limit_insufficient_quota_is_not_retried():
    """An exhausted quota never recovers by retrying, so it is one call."""
    llm = Stub(api_error(openai.RateLimitError, 429, {"code": "insufficient_quota"}))
    values = run_one(job_for(("image",)), llm)
    assert len(llm.calls) == 1
    assert values["error"]["code"] == "quota"


@pytest.mark.parametrize(
    ("outcome", "code"),
    [
        (
            {**good(), "parsed": None, "parsing_error": ModelRefusalError("no")},
            "refusal",
        ),
        (
            {
                **good(),
                "parsed": None,
                "parsing_error": OutputParserException("bad json"),
            },
            "invalid_output",
        ),
        (api_error(openai.AuthenticationError, 401), "auth"),
        (api_error(openai.BadRequestError, 400), "bad_request"),
    ],
    ids=["refusal", "parse_error", "auth", "bad_request"],
)
def test_refusal_auth_bad_request_make_one_attempt(outcome, code):
    """AC7: final failures make one attempt and keep their own code."""
    llm = Stub(outcome)
    values = run_one(job_for(("image",)), llm)
    assert len(llm.calls) == 1
    assert values["error"]["code"] == code
    assert "sk-" not in values["error"]["message"]


def test_invalid_json_reply_is_invalid_output():
    """AC7: a reply that is not the schema raises ValidationError and is never retried."""
    try:
        SearchRepresentation.model_validate({"search_text": 1})
    except ValidationError as exc:
        invalid = exc
    llm = Stub(invalid)
    values = run_one(job_for(("image",)), llm)
    assert len(llm.calls) == 1
    assert values["error"]["code"] == "invalid_output"


@pytest.mark.parametrize(
    ("finish_reason", "code"),
    [("length", "output_truncated"), ("content_filter", "content_filter")],
)
def test_unusable_finish_reason_is_a_failed_chunk(finish_reason, code):
    """A 200 reply the SDK refuses to parse (the recorded run: 1024 reasoning tokens) fails one chunk, never the stage."""

    def reply(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-rec",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-x-2026",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": finish_reason,
                        "message": {"role": "assistant", "content": ""},
                    }
                ],
                "usage": {
                    "prompt_tokens": 1739,
                    "completion_tokens": 1024,
                    "total_tokens": 2763,
                    "completion_tokens_details": {"reasoning_tokens": 1024},
                },
            },
        )

    llm = ChatOpenAI(
        model="gpt-x-2026",
        api_key="sk-test",
        max_retries=0,
        max_completion_tokens=1024,
        http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(reply)),
    ).with_structured_output(
        SearchRepresentation, method="json_schema", include_raw=True, strict=True
    )
    values = run_one(job_for(("image",)), llm)
    assert (values["status"], values["search_text"]) == ("failed", None)
    assert values["error"]["code"] == code
    assert "new run" in values["error"]["message"]


def test_empty_search_text_is_failed_empty_output():
    """A blank search_text is a failure, never stored as a completed row."""
    values = run_one(job_for(("image",)), Stub(good("   ")))
    assert (values["status"], values["error"]["code"]) == ("failed", "empty_output")


def test_missing_asset_file_fails_without_call(tmp_path):
    """A stored asset that is gone from disk fails the chunk before any model call."""
    (tmp_path / "a-image.png").unlink()
    llm = Stub(good())
    values = run_one(job_for(("image",)), llm)
    assert not llm.calls
    assert (values["error"]["code"], values["attempt"]) == ("asset_unavailable", 1)


def test_unclassified_exception_propagates():
    """A bug is not turned into a failed row."""
    with pytest.raises(KeyError):
        run_one(job_for(("image",)), Stub(KeyError("bug")))


def test_in_flight_calls_never_exceed_concurrency():
    """AC8: 20 jobs under concurrency 3 run at most 3 at once and do reach 3."""
    llm = Stub(good())
    snap = snapshot()
    saved = []

    async def save(job, values):
        saved.append(values)

    asyncio.run(
        run_jobs(
            [job_for(("image",)) for _ in range(20)],
            llm,
            cfg_of(snap),
            snap,
            lambda: None,
            save,
        )
    )
    assert (len(saved), llm.peak) == (20, 3)


def test_cancellation_stops_unstarted_chunks_and_finishes_inflight():
    """Cancelling keeps started calls persisted, starts no more, and re-raises."""
    llm = Stub(good())
    snap = snapshot(config__effective__summarization__concurrency=1)
    saved = []

    def check_cancelled():
        if llm.calls:
            raise InterruptedError

    async def save(job, values):
        saved.append(values)

    jobs = [job_for(("image",)) for _ in range(4)]
    with pytest.raises(InterruptedError):
        asyncio.run(run_jobs(jobs, llm, cfg_of(snap), snap, check_cancelled, save))
    assert (len(llm.calls), len(saved)) == (1, 1)


def test_backoff_uses_settings_and_attempt_number(monkeypatch):
    """Each retry asks backoff_delay for its attempt number with the configured base and cap."""
    seen = []
    monkeypatch.setattr(
        summarize,
        "backoff_delay",
        lambda n, base, cap: seen.append((n, base, cap)) or 0,
    )
    snap = snapshot(config__effective__summarization__max_retries=4)
    llm = Stub(api_error(openai.InternalServerError, 500))
    values = run_one(job_for(("image",), snap), llm, snap)
    settings = get_settings()
    assert seen == [
        (n, settings.pipeline_backoff_base_s, settings.pipeline_backoff_cap_s)
        for n in range(1, 5)
    ]
    assert (values["error"]["code"], values["attempt"]) == ("server_error", 5)
