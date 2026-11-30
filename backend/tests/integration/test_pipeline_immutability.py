"""pipeline_events is append-only at the SQLite level and run keys are unique (migration 0005)."""

import sqlite3

import pytest

_REPLACE = "INSERT OR REPLACE INTO pipeline_events VALUES "
_RUN = (
    "INSERT INTO pipeline_runs (id, document_version_id, snapshot_id, status,"
    " idempotency_key, attempt, cancel_requested, created_at)"
    " VALUES ('r1', 'v1', 's1', 'pending', 'k1', 1, 0, 'now')"
)
_STAGE = (
    "INSERT INTO stage_executions (id, run_id, stage, attempt, status)"
    " VALUES ('{id}', 'r1', 'upload', {attempt}, 'pending')"
)


@pytest.fixture
def conn(alembic, tmp_path):
    """A head-migrated database with one document version, snapshot, run and event."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    c = sqlite3.connect(db, isolation_level=None)
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("INSERT INTO knowledge_bases VALUES ('kb', 'n', 'n', NULL, 'now', 'now')")
    c.execute(
        "INSERT INTO documents VALUES ('d1', 'kb', 'f.pdf', 'pdf', 'c', 1, 1, NULL,"
        " 'p', 'uploaded', NULL, 'now', 'now')"
    )
    c.execute("INSERT INTO document_versions VALUES ('v1', 'd1', 1, 'uploaded', 'now')")
    c.execute("INSERT INTO run_snapshots VALUES ('s1', 'ingestion', '{}', 'h', 'now')")
    c.execute(_RUN)
    c.execute(
        "INSERT INTO pipeline_events VALUES ('e1', 'r1', 1, 'run.created', '{}', 'now')"
    )
    yield c
    c.close()


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE pipeline_events SET payload = '{\"x\":1}'",
        _REPLACE + "('e1', 'r1', 2, 'run.created', '{\"x\":1}', 'now')",
        _REPLACE + "('e2', 'r1', 1, 'run.created', '{\"x\":1}', 'now')",
    ],
)
def test_events_cannot_be_updated_or_replaced(conn, statement):
    """UPDATE and INSERT OR REPLACE (by id or by run and sequence) abort; history is untouched."""
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute(statement)
    assert conn.execute("SELECT id, payload FROM pipeline_events").fetchall() == [
        ("e1", "{}")
    ]


def test_deleting_the_document_cascades_through_runs_and_events(conn):
    """A plain DELETE through the FK cascade still works, so documents stay deletable."""
    conn.execute("DELETE FROM documents WHERE id = 'd1'")
    assert conn.execute("SELECT count(*) FROM pipeline_runs").fetchone() == (0,)
    assert conn.execute("SELECT count(*) FROM pipeline_events").fetchone() == (0,)


def test_duplicate_stage_attempt_and_idempotency_key_are_rejected(conn):
    """UNIQUE (run_id, stage, attempt) and UNIQUE idempotency_key reject duplicates."""
    conn.execute(_STAGE.format(id="x1", attempt=1))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(_STAGE.format(id="x2", attempt=1))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(_RUN.replace("'r1'", "'r2'"))


def test_bad_run_status_and_stage_name_are_rejected(conn):
    """The status and stage CHECK constraints reject values outside the vocabulary."""
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE pipeline_runs SET status = 'weird'")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(_STAGE.format(id="x1", attempt=1).replace("'upload'", "'nope'"))
