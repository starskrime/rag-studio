import sqlite3
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import session_scope
from app.ingestion import pipeline
from app.models import (
    Chunk,
    IndexVariant,
    KbChatSelection,
    KnowledgeBase,
    PipelineRun,
    VectorCleanupTask,
)


def _variant(run: PipelineRun, n: int, **kw) -> IndexVariant:
    values = {
        "id": f"var{n}", "knowledge_base_id": "kb", "index_variant_key": "k",
        "revision": n, "diagnostic": False, "ingestion_snapshot_id": run.snapshot_id,
        "created_by_run_id": None, "source_manifest": [], "source_manifest_hash": "h",
        "collection_name": f"idx_{n}", "status": "building", "embedding_model": "m",
        "embedding_dimensions": 8, "distance_metric": "cosine", "embedding_params": {},
        "created_at": datetime.now(UTC),
    }  # fmt: skip
    return IndexVariant(**{**values, **kw})


@pytest.fixture
def run(env, sent) -> PipelineRun:
    """A pipeline run of the seeded KB."""
    return pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key="k"
    )[0]


def _add(*rows) -> None:
    with session_scope(write=True) as s:
        s.add_all(rows)


def test_migration_up_down_creates_all_five_tables(alembic, tmp_path):
    """Head has the five tables; downgrading to 0008 drops them; a DB at 0008 with a chunk row upgrades."""
    tables = {
        "index_variants", "index_variant_documents", "index_records",
        "kb_chat_selection", "vector_cleanup_tasks",
    }  # fmt: skip

    def present(db) -> set[str]:
        with sqlite3.connect(db) as c:
            return {r[0] for r in c.execute("SELECT name FROM sqlite_master")} & tables

    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    assert present(db) == tables
    assert alembic(db, "downgrade", "0008_search_representations").returncode == 0
    assert present(db) == set()
    with sqlite3.connect(db) as c:
        c.execute("PRAGMA foreign_keys=OFF")
        c.execute(
            "INSERT INTO knowledge_bases (id, name, name_key, created_at, updated_at)"
            " VALUES ('kb', 'n', 'n', ?, ?)",
            ("2026-01-01", "2026-01-01"),
        )
    assert alembic(db, "upgrade", "head").returncode == 0
    assert present(db) == tables


def test_one_building_variant_per_kb_and_key(run):
    """Two concurrent builds of the same index key are impossible; a ready one or another key is fine."""
    _add(_variant(run, 1))
    with pytest.raises(IntegrityError):
        _add(_variant(run, 2))
    _add(_variant(run, 3, status="ready"), _variant(run, 4, index_variant_key="k2"))


def test_variant_check_constraints(run):
    """An unknown variant status is rejected by the database."""
    with pytest.raises(IntegrityError):
        _add(_variant(run, 1, status="nope"))


def test_selection_and_cleanup_check_constraints(run):
    """Unknown selected_by or cleanup status is rejected by the database."""
    _add(_variant(run, 1, status="ready"))
    now = datetime.now(UTC)
    with pytest.raises(IntegrityError):
        _add(
            KbChatSelection(
                knowledge_base_id="kb",
                index_variant_id="var1",
                selected_by="robot",
                updated_at=now,
            )
        )
    with pytest.raises(IntegrityError):
        _add(
            VectorCleanupTask(
                id="t",
                collection_name="c",
                where_json=None,
                status="bad",
                attempts=0,
                created_at=now,
                updated_at=now,
            )
        )


def test_deleting_a_run_keeps_the_variant(run):
    """Deleting the creating run only clears created_by_run_id: the variant is lineage."""
    _add(_variant(run, 1, created_by_run_id=run.id))
    with session_scope(write=True) as s:
        s.query(Chunk).delete()
        s.delete(s.get(PipelineRun, run.id))
    with session_scope() as s:
        assert s.get(IndexVariant, "var1").created_by_run_id is None


def test_deleting_a_kb_cascades_variants_and_selection(run):
    """Removing a knowledge base removes its variants and chat selection."""
    _add(_variant(run, 1, status="ready"))
    _add(
        KbChatSelection(
            knowledge_base_id="kb",
            index_variant_id="var1",
            selected_by="auto",
            updated_at=datetime.now(UTC),
        )
    )
    with session_scope(write=True) as s:
        s.delete(s.get(KnowledgeBase, "kb"))
    with session_scope() as s:
        assert s.scalars(select(IndexVariant)).all() == []
        assert s.scalars(select(KbChatSelection)).all() == []
