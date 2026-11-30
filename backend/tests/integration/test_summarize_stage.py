"""The `summarize` stage over canned chunks: rows, cache, retry of failed chunks only, cancellation. No live model."""

from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import openai
import pytest
from sqlalchemy import func, select, text, update

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.ingestion import pipeline, summarize
from app.ingestion.pipeline import StageResult
from app.models import (
    Artifact,
    Chunk,
    PipelineEvent,
    PipelineRun,
    SearchRepresentationRow,
    StageExecution,
)
from app.prompts import create_prompt
from tests.fakes import Stub, api_error, good

ASSET_KINDS = {"image": "image", "table": "table_image", "formula": "formula_crop"}
TEXT_ONLY = [("text",)] * 4
MIXED = [("text", "image")] * 3


class Scripted(Stub):
    """A structured model whose call fails for chunks marked `[bad]`; `hook` runs inside every call."""

    def __init__(self):
        super().__init__(good())
        self.bad = {"[bad]"}
        self.hook = None

    def with_structured_output(self, *args, **kwargs):
        return self

    async def ainvoke(self, messages):
        if self.hook:
            self.hook()
        if any(b in messages[1].content[0]["text"] for b in self.bad):
            self.calls.append(messages)
            raise api_error(openai.BadRequestError, 400)
        return await super().ainvoke(messages)


@pytest.fixture
def llm(monkeypatch):
    """A scripted model behind `summarize.chat_model`, with an API key present."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    get_settings.cache_clear()
    scripted = Scripted()
    monkeypatch.setattr(summarize, "chat_model", lambda *a, **k: scripted)
    return scripted


def seed_run(env, specs, key="k", bad=(), **launch) -> str:
    """Run a pipeline whose `partition` stub inserts one chunk per modality tuple (plus real image files)."""

    def partition(ctx):
        now = datetime.now(UTC)
        rows = []
        for i, modalities in enumerate(specs):
            refs = []
            for kind in modalities:
                if kind == "text":
                    continue
                data = f"img-{i}-{kind}".encode()
                aid = f"{ctx.run_id}-a{i}-{kind}"
                rel = f"runs/{ctx.run_id}/{aid}.png"
                (Path(get_settings().storage_root) / rel).parent.mkdir(
                    parents=True, exist_ok=True
                )
                (Path(get_settings().storage_root) / rel).write_bytes(data)
                digest = sha256(data).hexdigest()
                refs.append(
                    {"artifact_id": aid, "kind": ASSET_KINDS[kind], "sha256": digest}
                )
                rows.append(
                    Artifact(
                        id=aid, run_id=ctx.run_id, document_version_id=ctx.document_version_id,
                        kind=ASSET_KINDS[kind], relative_path=rel, mime="image/png",
                        sha256=digest, bytes=len(data), width_px=10, height_px=10,
                        page_number=1, provenance={}, created_at=now,
                    )
                )  # fmt: skip
            body = f"body {i}" + (" [bad]" if i in bad else "")
            rows.append(
                Chunk(
                    id=f"{ctx.run_id}-c{i}", run_id=ctx.run_id,
                    document_version_id=ctx.document_version_id, ordinal=i,
                    strategy="title", section_title=None, section_path=["Doc"],
                    original_text=body if "text" in modalities else "", pages=[1],
                    source_elements=[], asset_refs=refs,
                    table_html="<table/>" if "table" in modalities else None,
                    bboxes=[], association=[], content_hash=f"h{i}", params={},
                    modalities=list(modalities),
                    summarization_required=modalities != ("text",),
                    classification={"uncertain": False}, status="classified",
                    created_at=now,
                )
            )  # fmt: skip
        ctx.write(lambda s: s.add_all(rows))
        return StageResult(counts={}, artifact_refs=[])

    pipeline.STAGES["partition"] = partition
    pipeline.STAGES["summarize"] = summarize.summarize_stage
    run_id = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key=key, **launch
    )[0].id
    pipeline.run_pipeline_task(run_id)
    return run_id


def rows_of(run_id) -> list[SearchRepresentationRow]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(SearchRepresentationRow)
                .join(Chunk)
                .where(SearchRepresentationRow.run_id == run_id)
                .order_by(Chunk.ordinal)
            )
        )


def run_state(run_id) -> tuple[str, dict | None]:
    """The run's status and the summarize stage's error."""
    with session_scope() as s:
        stage = s.scalars(
            select(StageExecution)
            .where(StageExecution.run_id == run_id, StageExecution.stage == "summarize")
            .order_by(StageExecution.attempt.desc())
        ).first()
        return s.get(PipelineRun, run_id).status, stage.error


def test_text_only_stage_makes_zero_calls(env, llm):
    """AC1: a run of text-only chunks never reaches the model and stores them as skipped/text_only."""
    run_id = seed_run(env, TEXT_ONLY)
    assert llm.calls == []
    assert {
        (r.status, r.skip_reason, r.representation_type) for r in rows_of(run_id)
    } == {("skipped", "text_only", "original_text")}
    assert run_state(run_id)[0] == "completed"
    assert summarize.summary(run_id)["skipped_text_only"] == 4


def test_stage_persists_rows_events_and_counts(env, llm):
    """AC5: mixed chunks give completed and skipped rows, a progress event and counts equal to the row sums."""
    run_id = seed_run(env, [("text",), ("text", "image"), ("image", "table")])
    rows = rows_of(run_id)
    assert [r.status for r in rows] == ["skipped", "completed", "completed"]
    assert (
        rows[1].ai_input["images"][0]["sha256"]
        and rows[1].usage["input_tokens"] == 1000
    )
    with session_scope() as s:
        assert not s.scalar(
            select(func.count()).where(
                SearchRepresentationRow.status == "skipped",
                SearchRepresentationRow.ai_input.is_not(None),
            )
        )
        stage = s.scalars(
            select(StageExecution).where(
                StageExecution.run_id == run_id, StageExecution.stage == "summarize"
            )
        ).one()
        events = list(
            s.scalars(
                select(PipelineEvent.payload).where(
                    PipelineEvent.event_type == "chunk.progress"
                )
            )
        )
    assert {
        "stage": "summarize",
        "done": 3,
        "total": 3,
        "failed": 0,
        "skipped": 1,
    } in events
    counts = stage.counts
    assert counts == summarize.summary(run_id)
    assert (counts["total"], counts["ai_completed"], counts["skipped_text_only"]) == (
        3,
        2,
        1,
    )
    assert counts["input_tokens"] == 2000 and counts["output_tokens"] == 1000
    priced = [r.cost for r in rows if r.cost is not None]
    assert counts["cost"] == (pytest.approx(sum(priced)) if priced else None)


def test_failed_chunks_keep_completed_rows_and_retry_calls_only_failed(env, llm):
    """AC10: a failed run keeps its 8 completed rows; retry calls the 2 failed chunks only."""
    run_id = seed_run(env, [("text", "image")] * 10, bad={2, 5})
    status, error = run_state(run_id)
    assert status == "failed" and "2 of 10 chunks failed" in error["message"]
    before = {r.chunk_id: r for r in rows_of(run_id)}
    assert sorted(r.status for r in before.values()).count("completed") == 8
    assert all(r.search_text is None for r in before.values() if r.status == "failed")
    llm.bad.clear()
    llm.calls.clear()
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert len(llm.calls) == 2
    after = {r.chunk_id: r for r in rows_of(run_id)}
    assert {r.status for r in after.values()} == {"completed"}
    for cid, row in after.items():
        if before[cid].status == "completed":
            assert row.updated_at == before[cid].updated_at
        else:
            assert (row.attempt, row.id) == (2, before[cid].id)


def test_identical_rerun_hits_cache_without_calls(env, llm):
    """AC9: the same inputs in a new run copy the first row without a call; another prompt version misses."""
    first = rows_of(seed_run(env, MIXED))
    llm.calls.clear()
    second = rows_of(seed_run(env, MIXED, key="k2"))
    assert llm.calls == []
    assert [r.cache_source_id for r in second] == [r.id for r in first]
    assert all(r.cache_hit and r.usage is None and r.cost is None for r in second)
    assert [r.search_text for r in second] == [r.search_text for r in first]

    with session_scope(write=True) as s:
        p = create_prompt(
            s, purpose="search_text", name="Mine", description=None, template=None
        )
        mine = p.id
        version = s.execute(
            text("select id from prompt_versions where prompt_id = :p"), {"p": mine}
        ).scalar_one()
    seed_run(env, MIXED, key="k3", prompt_version_ids={"search_text": version})
    assert len(llm.calls) == 3


def test_undeclared_placeholder_fails_before_any_call(env, llm, monkeypatch):
    """AC12: a template placeholder outside the declared variables fails the stage with its name, zero calls."""
    real = summarize.render

    def render(prompt, variables):
        user = prompt["template"]["user"] + " {{foo}}"
        return real(
            {**prompt, "template": {**prompt["template"], "user": user}}, variables
        )

    monkeypatch.setattr(summarize, "render", render)
    run_id = seed_run(env, MIXED)
    status, error = run_state(run_id)
    assert status == "failed" and "foo" in error["message"]
    assert llm.calls == [] and rows_of(run_id) == []


def test_diagnostic_snapshot_skips_every_multimodal_chunk(env, llm):
    """AC15: a raw_text_only run makes no call; the same chunks under a normal snapshot get one call each."""
    specs = [("text", "image"), ("image",)]
    diag = seed_run(env, specs, diagnostic="raw_text_only")
    assert llm.calls == []
    assert [r.skip_reason for r in rows_of(diag)] == [
        "diagnostic_raw_text",
        "diagnostic_no_text",
    ]
    seed_run(env, specs, key="k2")
    assert len(llm.calls) == 2


def test_no_db_transaction_is_open_during_a_call(env, llm):
    """No write transaction is held while the model call runs, so another writer is never blocked."""
    wrote = []

    def hook():
        write_with_retry(lambda s: s.execute(text("select 1")), attempts=1)
        wrote.append(True)

    llm.hook = hook
    run_id = seed_run(env, MIXED)
    assert len(wrote) == 3 and run_state(run_id)[0] == "completed"


def test_cancel_between_chunks_then_resume_calls_only_missing(env, llm):
    """Rows are the checkpoint: after a cancel the finished chunk stays and a retry calls only the rest."""
    llm.hook = lambda: write_with_retry(
        lambda s: s.execute(update(PipelineRun).values(cancel_requested=True))
    )
    run_id = seed_run(env, MIXED, overrides={"summarization": {"concurrency": 1}})
    assert run_state(run_id)[0] == "cancelled"
    assert [r.status for r in rows_of(run_id)] == ["completed"]
    llm.hook = None
    llm.calls.clear()
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert len(llm.calls) == 2
    assert {r.status for r in rows_of(run_id)} == {"completed"}


def test_missing_key_without_fake_is_a_stage_error(env, monkeypatch):
    """Without OPENAI_API_KEY and without the fake the stage names the key instead of storing N auth failures."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("RAG_FAKE_AI", "false")
    get_settings.cache_clear()
    run_id = seed_run(env, MIXED[:1])
    status, error = run_state(run_id)
    assert status == "failed" and "OPENAI_API_KEY" in error["message"]
    assert rows_of(run_id) == []
