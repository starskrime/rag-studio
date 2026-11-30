"""config_versions and run_snapshots are write-once at the SQLite level (migration 0004)."""

import sqlite3

import pytest

_VERSION = (
    "INSERT INTO config_versions VALUES"
    " ('v1', 'p1', 1, NULL, '{}', 'h1', 1, NULL, 'now')"
)
_SNAPSHOT = "INSERT INTO run_snapshots VALUES ('s1', 'ingestion', '{}', 'h1', 'now')"
_VR = "INSERT OR REPLACE INTO config_versions VALUES "
_SR = "INSERT OR REPLACE INTO run_snapshots VALUES "


@pytest.fixture
def conn(alembic, tmp_path):
    """A head-migrated database holding one profile, one config version and one snapshot."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    c = sqlite3.connect(db, isolation_level=None)
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("INSERT INTO config_profiles VALUES ('p1', 'default', NULL, 'now')")
    c.execute(_VERSION)
    c.execute(_SNAPSHOT)
    yield c
    c.close()


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE config_versions SET note = 'x'",
        "DELETE FROM config_versions",
        _VR + "('v1', 'p1', 2, NULL, '{\"n\":1}', 'h2', 1, NULL, 'now')",
        _VR + "('v2', 'p1', 1, NULL, '{\"n\":1}', 'h2', 1, NULL, 'now')",
        "UPDATE run_snapshots SET hash = 'x'",
        "DELETE FROM run_snapshots",
        _SR + "('s1', 'retrieval', '{\"n\":1}', 'h2', 'now')",
        _SR + "('s2', 'ingestion', '{\"n\":1}', 'h1', 'now')",
    ],
)
def test_raw_sql_cannot_change_remove_or_replace_a_row(conn, statement):
    """UPDATE, DELETE and INSERT OR REPLACE (by id or natural key) abort; rows are untouched."""
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute(statement)
    assert conn.execute("SELECT effective, note FROM config_versions").fetchall() == [
        ("{}", None)
    ]
    assert conn.execute("SELECT canonical, hash FROM run_snapshots").fetchall() == [
        ("{}", "h1")
    ]


def test_snapshot_kind_outside_the_four_is_rejected(conn):
    """The kind CHECK allows only ingestion, retrieval, generation and judge."""
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO run_snapshots VALUES ('s9', 'other', '{}', 'h9', 'now')"
        )
