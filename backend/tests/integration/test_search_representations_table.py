import sqlite3
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import session_scope
from app.ingestion import pipeline
from app.models import Chunk, PipelineRun, SearchRepresentationRow


def _chunk(run_id: str, n: int) -> Chunk:
    return Chunk(
        id=f"c{n}", run_id=run_id, document_version_id="v0", ordinal=n,
        strategy="basic", section_path=[], original_text="t", pages=[],
        source_elements=[], asset_refs=[], bboxes=[], association=[],
        content_hash="h", params={}, status="chunked",
        created_at=datetime.now(UTC),
    )  # fmt: skip


def _rep(run_id: str, chunk_id: str, **kw) -> SearchRepresentationRow:
    now = datetime.now(UTC)
    values = {
        "id": f"r-{chunk_id}-{len(kw)}", "chunk_id": chunk_id, "run_id": run_id,
        "representation_type": "original_text", "status": "skipped",
        "skip_reason": "text_only", "search_text": "t", "formula_transcriptions": [],
        "warnings": [], "schema_version": 1, "cache_key": "k", "cache_hit": False,
        "attempt": 1, "created_at": now, "updated_at": now,
    }  # fmt: skip
    return SearchRepresentationRow(**{**values, **kw})


@pytest.fixture
def run_id(env, sent) -> str:
    """A pipeline run with two chunks."""
    run = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k"
    )[0]
    with session_scope(write=True) as s:
        s.add_all([_chunk(run.id, 0), _chunk(run.id, 1)])
    return run.id


def test_migration_creates_table_with_indexes_and_downgrades(alembic, tmp_path):
    """Head has the table and its two indexes; downgrading one step drops it."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    with sqlite3.connect(db) as c:
        names = {r[1] for r in c.execute("PRAGMA index_list(search_representations)")}
    assert "ix_search_representations_run_id_status" in names
    assert "ix_search_representations_cache_key" in names
    assert alembic(db, "downgrade", "0007_chunks").returncode == 0
    with sqlite3.connect(db) as c:
        assert not c.execute(
            "SELECT 1 FROM sqlite_master WHERE name='search_representations'"
        ).fetchone()


def test_chunk_id_is_unique(run_id):
    """A chunk has at most one representation row."""
    with session_scope(write=True) as s:
        s.add(_rep(run_id, "c0"))
    with pytest.raises(IntegrityError), session_scope(write=True) as s:
        s.add(_rep(run_id, "c0", id="other"))


@pytest.mark.parametrize(
    "bad",
    [
        {"status": "done"},
        {"representation_type": "x"},
        {"skip_reason": "x"},
    ],
)
def test_status_and_skip_reason_checks(run_id, bad):
    """Values outside the allowed status, type and skip_reason sets are rejected."""
    with pytest.raises(IntegrityError), session_scope(write=True) as s:
        s.add(_rep(run_id, "c0", **bad))


def test_deleting_a_chunk_or_run_cascades(run_id):
    """Rows disappear with their chunk or run, so a chunk-stage rerun orphans nothing."""
    with session_scope(write=True) as s:
        s.add_all([_rep(run_id, "c0"), _rep(run_id, "c1")])
    with session_scope(write=True) as s:
        s.delete(s.get(Chunk, "c0"))
    with session_scope() as s:
        assert [r.chunk_id for r in s.scalars(select(SearchRepresentationRow))] == [
            "c1"
        ]
    with session_scope(write=True) as s:
        s.delete(s.get(PipelineRun, run_id))
    with session_scope() as s:
        assert s.scalars(select(SearchRepresentationRow)).first() is None
