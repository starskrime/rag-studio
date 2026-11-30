"""The `chunk` stage on a canned T08 partition: rows, recorded parameters, no drops, idempotent reruns."""

from importlib.metadata import version

import pytest
from sqlalchemy import select, update

from app.db import session_scope, write_with_retry
from app.ingestion import chunk, pipeline
from app.ingestion.chunk import ChunkDraft
from app.models import Chunk, ConfigVersion, PipelineRun, StageExecution
from app.pipeline_config import (
    ChunkBasic,
    ChunkCount,
    ChunkRecursive,
    ChunkTitle,
    save_version,
)
from tests.integration.test_partition_stage import (  # noqa: F401  (fixtures)
    artifacts,
    child,
    pdf,
    run_stage,
)

pytestmark = pytest.mark.usefixtures("child")

VARIANTS = {
    "title": ChunkTitle(),
    "basic": ChunkBasic(),
    "count_element": ChunkCount(target_count=3, overlap=1),
    "count_token": ChunkCount(count_unit="token", target_count=8, overlap=2),
    "recursive": ChunkRecursive(chunk_size=40, chunk_overlap=5),
}


def with_chunking(version_id: str, group) -> str:
    """Save a copy of a config version whose chunking group is `group`; returns its id."""

    def save(s):
        v = s.get(ConfigVersion, version_id)
        eff = {**v.effective, "chunking": group.model_dump()}
        return save_version(
            s, v.profile_id, effective=eff, note=None, parent_revision=v.revision
        )[0].id

    return write_with_retry(save)


def run_chunk(env, group=None, key="k") -> str:
    pipeline.STAGES["chunk"] = chunk.chunk_stage
    return run_stage(with_chunking(env, group) if group else env, key)


def rows(run_id) -> list[Chunk]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(Chunk).where(Chunk.run_id == run_id).order_by(Chunk.ordinal)
            )
        )


def stage_counts(run_id) -> dict:
    with session_scope() as s:
        return (
            s.scalars(
                select(StageExecution).where(
                    StageExecution.run_id == run_id, StageExecution.stage == "chunk"
                )
            )
            .one()
            .counts
        )


def test_title_defaults_are_recorded_on_counts_and_rows(env):
    """AC1: the exact parameters sent to chunk_by_title and the library versions are stored."""
    run_id = run_chunk(env)
    counts = stage_counts(run_id)
    assert counts["strategy"] == "title"
    assert (
        counts["effective_params"].items()
        >= {
            "max_characters": 4000,
            "new_after_n_chars": 3000,
            "combine_text_under_n_chars": 0,
            "multipage_sections": True,
            "include_orig_elements": True,
        }.items()
    )
    assert counts["library_versions"] == {
        "unstructured": version("unstructured"),
        "langchain-text-splitters": version("langchain-text-splitters"),
        "tiktoken": version("tiktoken"),
    }
    assert counts["chunks"] == len(rows(run_id)) > 0
    assert {c.params["effective_params"]["max_characters"] for c in rows(run_id)} == {
        4000
    }


@pytest.mark.parametrize("name", VARIANTS)
def test_every_strategy_drops_nothing(env, name):
    """AC2: each strategy stores every non-empty element and every asset, and counts zero dropped visuals."""
    run_id = run_chunk(env, VARIANTS[name])
    assert pipeline_status(run_id) == "completed"
    chunks = rows(run_id)
    seen_assets = {a["artifact_id"] for c in chunks for a in c.asset_refs}
    assets = {
        a.id
        for a in artifacts(run_id)
        if a.kind in ("image", "table_image", "formula_crop")
    }
    assert assets <= seen_assets
    assert stage_counts(run_id)["visual_elements"]["dropped"] == 0
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))


def pipeline_status(run_id) -> str:
    with session_scope() as s:
        return s.get(PipelineRun, run_id).status


def test_a_dropped_visual_fails_the_stage_with_a_fix(env, monkeypatch):
    """AC2: when coverage reports a dropped id the stage raises StageError instead of continuing."""
    real = chunk.build_chunks
    monkeypatch.setattr(
        chunk, "build_chunks", lambda *a: [d for d in real(*a) if not d.asset_refs]
    )
    run_id = run_chunk(env)
    assert pipeline_status(run_id) == "failed"
    assert rows(run_id) == []
    with session_scope() as s:
        error = (
            s.scalars(
                select(StageExecution).where(
                    StageExecution.run_id == run_id, StageExecution.stage == "chunk"
                )
            )
            .one()
            .error
        )
    assert "left out" in error["message"] and "report it" in error["message"]


def test_rerun_of_a_run_gives_identical_ids_and_hashes(env):
    """AC8: retrying the chunk stage of one run yields the same ids and content hashes, no duplicates."""
    run_id = run_chunk(env)
    first = [(c.id, c.content_hash) for c in rows(run_id)]
    write_with_retry(
        lambda s: s.execute(
            update(PipelineRun).where(PipelineRun.id == run_id).values(status="failed")
        )
    )
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert [(c.id, c.content_hash) for c in rows(run_id)] == first


def test_another_strategy_and_another_run_get_their_own_ids(env):
    """AC8: a different strategy gives other ids, and a second run of the same version inserts without a key clash."""
    a = run_chunk(env, key="a")
    b = run_chunk(env, key="b")
    c = run_chunk(env, ChunkBasic(), key="c")
    ids = [{x.id for x in rows(r)} for r in (a, b, c)]
    assert ids[0].isdisjoint(ids[1]) and ids[0].isdisjoint(ids[2])
    assert pipeline_status(b) == "completed"
    assert [x.content_hash for x in rows(a)] == [x.content_hash for x in rows(b)]


def test_rows_read_back_equal_the_drafts(env, monkeypatch):
    """AC12: source_elements, asset_refs, bboxes and association survive the database round trip."""
    seen = []
    real = chunk.build_chunks
    monkeypatch.setattr(
        chunk, "build_chunks", lambda *a: seen.append(real(*a)) or seen[-1]
    )
    run_id = run_chunk(env)
    for draft, row in zip(seen[0], rows(run_id), strict=True):
        assert isinstance(draft, ChunkDraft)
        assert row.source_elements == [r.model_dump() for r in draft.source_elements]
        assert (row.asset_refs, row.bboxes, row.association, row.table_html) == (
            draft.asset_refs,
            draft.bboxes,
            draft.association,
            draft.table_html,
        )
        assert (row.original_text, row.pages, row.content_hash) == (
            draft.original_text,
            draft.pages,
            draft.content_hash,
        )


def test_an_assetless_image_is_stored_skipped_and_counted_as_visual(env):
    """AC7: the canned crop-less image becomes a skipped no_asset chunk, counted as a visual in the stage result."""
    run_id = run_chunk(env)
    skipped = [c for c in rows(run_id) if c.status == "skipped"]
    assert [c.skip_reason for c in skipped] == ["no_asset"]
    assert (skipped[0].modalities, skipped[0].summarization_required) == (None, None)
    counts = stage_counts(run_id)
    assert counts["skipped"] == 1 and counts["empty_elements"] == 0
    assert counts["visual_elements"]["standalone"] >= 1
    assert {c.status for c in rows(run_id)} == {"chunked", "skipped"}


def test_a_failure_before_the_write_leaves_no_rows(env, monkeypatch):
    """An exception after build_chunks and before the write stores nothing."""
    monkeypatch.setattr(chunk, "coverage", lambda *a: 1 / 0)
    run_id = run_chunk(env)
    assert pipeline_status(run_id) == "failed"
    assert rows(run_id) == []


def test_a_cancelled_run_stores_no_chunks(env, monkeypatch):
    """The last cancel check precedes the write, so a cancelled attempt leaves no rows."""
    real = chunk.coverage

    def cancel(*a):
        write_with_retry(
            lambda s: s.execute(update(PipelineRun).values(cancel_requested=True))
        )
        return real(*a)

    monkeypatch.setattr(chunk, "coverage", cancel)
    run_id = run_chunk(env)
    assert pipeline_status(run_id) == "cancelled"
    assert rows(run_id) == []


def test_a_stale_attempt_writes_no_rows(env, monkeypatch):
    """A newer attempt owns the run: ctx.write is a no-op for this one."""
    real = chunk.coverage

    def supersede(*a):
        write_with_retry(
            lambda s: s.execute(
                update(PipelineRun).values(attempt=PipelineRun.attempt + 1)
            )
        )
        return real(*a)

    monkeypatch.setattr(chunk, "coverage", supersede)
    run_id = run_chunk(env)
    assert rows(run_id) == []
