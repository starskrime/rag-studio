import sqlite3

import pytest

_TRIGGERS = {
    "evaluation_judgments_succeeded_no_update",
    "evaluation_judgments_succeeded_no_delete",
    "evaluation_reviews_no_update",
    "evaluation_reviews_no_delete",
}


def _triggers(conn) -> set[str]:
    return {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' "
            "AND (name LIKE 'evaluation_judgments%' OR name LIKE 'evaluation_reviews%')"
        )
    }


@pytest.fixture
def db(alembic, tmp_path):
    """A migrated file DB holding one judgment row per status (foreign keys off) and one review."""
    path = tmp_path / "app.db"
    assert alembic(path, "upgrade", "head").returncode == 0
    conn = sqlite3.connect(path, isolation_level=None)
    for jid, status in (("jp", "pending"), ("js", "succeeded")):
        conn.execute(
            "INSERT INTO evaluation_judgments (id, result_id, judge_snapshot_id, "
            "prompt_version_id, requested_model, status, attempt, attempts, created_at) "
            f"VALUES ('{jid}', 'r_{jid}', 's', 'p', 'm', '{status}', 0, '[]', 'now')"
        )
    conn.execute(
        "INSERT INTO evaluation_reviews (id, judgment_id, correctness, faithfulness, "
        "note, created_at) VALUES ('rv', 'js', 1, 2, '', 'now')"
    )
    yield conn, path
    conn.close()


def test_head_tables_roundtrip_and_no_drift(alembic, db, migration_head):
    """The DB is at the head revision; the three tables exist; there is no model drift; downgrade drops triggers and re-upgrade restores them."""
    conn, path = db
    assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (
        migration_head,
    )
    tables = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {
        "evaluation_result_metrics",
        "evaluation_judgments",
        "evaluation_reviews",
    } <= tables
    checked = alembic(path, "check")
    assert checked.returncode == 0, checked.stderr
    assert _triggers(conn) == _TRIGGERS
    assert alembic(path, "downgrade", "0014_experiments").returncode == 0
    assert _triggers(conn) == set()
    assert alembic(path, "upgrade", "head").returncode == 0
    assert _triggers(conn) == _TRIGGERS


def test_succeeded_judgment_is_immutable_pending_is_not(db):
    """A succeeded judgment cannot be updated or deleted; a pending one can be updated."""
    conn, _ = db
    for sql in (
        "UPDATE evaluation_judgments SET attempt = 1 WHERE id = 'js'",
        "DELETE FROM evaluation_judgments WHERE id = 'js'",
    ):
        with pytest.raises(sqlite3.DatabaseError, match="immutable"):
            conn.execute(sql)
    conn.execute("UPDATE evaluation_judgments SET status = 'running' WHERE id = 'jp'")


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE evaluation_reviews SET note = 'x' WHERE id = 'rv'",
        "DELETE FROM evaluation_reviews WHERE id = 'rv'",
    ],
)
def test_reviews_are_append_only(db, sql):
    """A stored review cannot be updated or deleted."""
    conn, _ = db
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        conn.execute(sql)


def test_judgment_unique_per_result_and_judge_snapshot(db):
    """A second judgment for the same (result, judge snapshot) violates the unique key."""
    conn, _ = db
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO evaluation_judgments (id, result_id, judge_snapshot_id, "
            "prompt_version_id, requested_model, status, attempt, attempts, created_at) "
            "VALUES ('dup', 'r_jp', 's', 'p', 'm', 'pending', 0, '[]', 'now')"
        )


def test_review_score_check_rejects_three(db):
    """A review score outside 0..2 is rejected by the CHECK constraint."""
    conn, _ = db
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO evaluation_reviews (id, judgment_id, correctness, "
            "faithfulness, note, created_at) VALUES ('bad', 'js', 3, NULL, '', 'now')"
        )
