import sqlite3

import pytest
from sqlalchemy import create_engine, inspect

_TABLES = ("evaluation_datasets", "dataset_versions", "evaluation_cases")
_TRIGGER_SQL = "SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE ?"

_VERSION = (
    "INSERT INTO dataset_versions (id, dataset_id, revision, content_hash, "
    "source_manifest, rubric, note, created_at) "
    "VALUES ('{id}', 'd1', {rev}, '{h}', '[]', '{{}}', '', 'now')"
)
_CASE = (
    "INSERT INTO evaluation_cases (id, version_id, case_id, position, question, "
    "expected_answer, answer_criteria, evidence_anchors, modality, category, "
    "difficulty, answerable) VALUES ('{id}', 'v1', '{cid}', {pos}, 'q', '', '[]', "
    "'[]', 'text', 'c', 'easy', 0)"
)


@pytest.fixture
def db(alembic, tmp_path):
    """A migrated file DB with one dataset, one version and one case (foreign keys on)."""
    path = tmp_path / "app.db"
    assert alembic(path, "upgrade", "head").returncode == 0
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute(
        "INSERT INTO evaluation_datasets (id, name, description, created_at) "
        "VALUES ('d1', 'n', '', 'now')"
    )
    conn.execute(_VERSION.format(id="v1", rev=1, h="h1"))
    conn.execute(_CASE.format(id="c1", cid="a", pos=0))
    yield conn, path
    conn.close()


def _triggers(path) -> set[str]:
    with sqlite3.connect(path) as conn:
        return {
            r[0]
            for t in ("dataset_versions", "evaluation_cases")
            for r in conn.execute(_TRIGGER_SQL, (f"{t}_no_%",))
        }


def test_head_tables_and_unique_constraints(alembic, db):
    """Head is 0013 and the three tables carry their unique constraints."""
    conn, path = db
    assert "0013_evaluation_datasets" in alembic(path, "heads").stdout
    assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (
        "0013_evaluation_datasets",
    )
    engine = create_engine(f"sqlite:///{path}")
    try:
        insp = inspect(engine)
        found = {
            t: {tuple(u["column_names"]) for u in insp.get_unique_constraints(t)}
            for t in _TABLES
        }
    finally:
        engine.dispose()
    assert found["evaluation_datasets"] == {("name",)}
    assert found["dataset_versions"] == {
        ("dataset_id", "revision"),
        ("dataset_id", "content_hash"),
    }
    assert found["evaluation_cases"] == {
        ("version_id", "case_id"),
        ("version_id", "position"),
    }
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_no_drift_and_downgrade_roundtrip_restores_triggers(alembic, db):
    """alembic check finds no drift; downgrade removes the six triggers and upgrade restores them."""
    _, path = db
    checked = alembic(path, "check")
    assert checked.returncode == 0, checked.stderr
    assert len(_triggers(path)) == 6
    assert alembic(path, "downgrade", "0012_conversations").returncode == 0
    assert _triggers(path) == set()
    assert alembic(path, "upgrade", "head").returncode == 0
    assert len(_triggers(path)) == 6


@pytest.mark.parametrize("table", ["dataset_versions", "evaluation_cases"])
@pytest.mark.parametrize(
    "stmt",
    [
        "UPDATE {t} SET {col} = {col}",
        "DELETE FROM {t}",
        "INSERT OR REPLACE INTO {t} ({sel}) SELECT {sel} FROM {t}",
        "NATURAL",
    ],
    ids=["update", "delete", "replace_by_id", "replace_by_natural_key"],
)
def test_history_rows_are_immutable(db, table, stmt):
    """UPDATE, DELETE and both kinds of INSERT OR REPLACE abort on versions and cases."""
    conn, _ = db
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    sel = ", ".join(cols)
    if stmt == "NATURAL":
        # a new id with the same natural key: REPLACE would delete the old row silently
        new_id = "'new'"
        sel_new = ", ".join(new_id if c == "id" else c for c in cols)
        stmt = f"INSERT OR REPLACE INTO {{t}} ({sel}) SELECT {sel_new} FROM {{t}}"
        sel = sel_new
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        conn.execute(stmt.format(t=table, col="id", sel=sel))


def test_fresh_rows_insert_and_dataset_rows_stay_mutable(db):
    """A new case or version inserts; the dataset name is unique; archived_at updates."""
    conn, _ = db
    conn.execute(_CASE.format(id="c2", cid="b", pos=1))
    conn.execute(_VERSION.format(id="v2", rev=2, h="h2"))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        conn.execute(
            "INSERT INTO evaluation_datasets (id, name, description, created_at) "
            "VALUES ('d2', 'n', '', 'now')"
        )
    conn.execute("UPDATE evaluation_datasets SET archived_at = 'now' WHERE id = 'd1'")
