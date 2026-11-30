"""The `classify` stage after `chunk` on a canned T08 run: every row filled, idempotent, counts match."""

import pytest
from sqlalchemy import select

from app.db import session_scope
from app.ingestion import chunk, pipeline
from app.models import StageExecution
from tests.integration.test_chunk_stage import (  # noqa: F401  (fixtures)
    VARIANTS,
    child,
    pdf,
    rows,
)
from tests.integration.test_chunk_stage import (
    run_chunk as run_chunk_only,
)


def run_chunk(env, group=None, key="k") -> str:
    pipeline.STAGES["classify"] = chunk.classify_stage
    return run_chunk_only(env, group, key)


pytestmark = pytest.mark.usefixtures("child")


def classify_counts(run_id) -> dict:
    with session_scope() as s:
        return (
            s.scalars(
                select(StageExecution).where(
                    StageExecution.run_id == run_id, StageExecution.stage == "classify"
                )
            )
            .one()
            .counts
        )


def test_classify_fills_every_row_and_counts_match(env):
    """AC6/AC7: live rows become classified with modalities and a flag, skipped rows stay skipped, counts equal the rows."""
    run_id = run_chunk(env)
    chunks = rows(run_id)
    live = [c for c in chunks if c.status != "skipped"]
    assert live and all(c.status == "classified" for c in live)
    assert all(
        c.modalities and c.classification["modalities"] == c.modalities for c in live
    )
    assert all(
        c.summarization_required == bool(set(c.modalities) - {"text"}) for c in live
    )
    assert all(
        c.modalities == [] and not c.summarization_required
        for c in chunks
        if c.status == "skipped"
    )
    counts = classify_counts(run_id)
    assert counts["classified"] == len(live)
    assert counts["skipped"] == len(chunks) - len(live)
    assert counts["summarization_required"] == sum(
        c.summarization_required for c in live
    )
    assert counts["text_only"] == len(live) - counts["summarization_required"]


def signature(run_id) -> list:
    """Per chunk in order: modalities, flag and the element triggers (artifact ids differ per run)."""
    return [
        (
            c.modalities,
            c.summarization_required,
            [t for t in c.classification["triggers"] if "element_id" in t],
        )
        for c in rows(run_id)
    ]


def test_classification_is_identical_on_a_second_run(env):
    """A second run of the same config classifies every chunk with the same values."""
    assert signature(run_chunk(env)) == signature(run_chunk(env, key="k2"))


@pytest.mark.parametrize("name", VARIANTS)
def test_classify_completes_for_every_strategy(env, name):
    """Classify updates only its own columns (the immutable trigger would abort anything else) under every strategy."""
    chunks = rows(run_chunk(env, VARIANTS[name]))
    assert all(c.status in ("classified", "skipped") for c in chunks)
