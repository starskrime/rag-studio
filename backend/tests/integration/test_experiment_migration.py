import sqlite3

import pytest
import sqlalchemy
from sqlalchemy import create_engine, inspect
from sqlalchemy.dialects.sqlite import insert

from app.models import EvaluationResult

_TABLES = (
    "experiments",
    "experiment_variants",
    "evaluation_runs",
    "evaluation_results",
    "experiment_events",
)
_TRIGGERS = 9


def _triggers(conn) -> set[str]:
    return {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' "
            "AND (name LIKE 'experiment%')"
        )
    }


@pytest.fixture
def db(alembic, tmp_path):
    """A migrated file DB (foreign keys off) holding one experiment, one variant and one result."""
    path = tmp_path / "app.db"
    assert alembic(path, "upgrade", "head").returncode == 0
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute(
        "INSERT INTO experiments (id, name, dataset_version_id, manifest, "
        "manifest_hash, source_manifest_hash, status, repetitions, case_concurrency, "
        "include_followups, max_llm_calls, cancel_requested, created_at) "
        "VALUES ('e1', 'n', 'dv', '{}', 'h', 's', 'draft', 1, 2, 0, 500, 0, 'now')"
    )
    conn.execute(
        "INSERT INTO experiment_variants (id, experiment_id, label, position, "
        "index_variant_id, retrieval_snapshot_id, generation_snapshot_id, "
        "judge_snapshot_id, factors) VALUES ('v1', 'e1', 'a', 0, 'iv', 'r', 'g', 'j', '{}')"
    )
    conn.execute(
        "INSERT INTO experiment_events VALUES ('e1', 1, 'experiment.created', '{}', 'now')"
    )
    yield conn, path
    conn.close()


def test_head_tables_constraints_and_roundtrip(alembic, db):
    """Head is 0014; the unique keys exist; there is no drift; downgrade and re-upgrade restore the triggers."""
    conn, path = db
    assert "0014_experiments" in alembic(path, "heads").stdout
    assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (
        "0014_experiments",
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
    assert found["experiments"] == {("idempotency_key",)}
    assert ("experiment_variant_id", "repetition", "case_id") in found[
        "evaluation_results"
    ]
    assert found["evaluation_runs"] == {("experiment_variant_id", "repetition")}
    assert found["experiment_variants"] == {
        ("experiment_id", "label"),
        (
            "experiment_id",
            "index_variant_id",
            "retrieval_snapshot_id",
            "generation_snapshot_id",
        ),
    }
    checked = alembic(path, "check")
    assert checked.returncode == 0, checked.stderr
    assert len(_triggers(conn)) == _TRIGGERS
    assert alembic(path, "downgrade", "0013_evaluation_datasets").returncode == 0
    assert _triggers(conn) == set()
    assert alembic(path, "upgrade", "head").returncode == 0
    assert len(_triggers(conn)) == _TRIGGERS


@pytest.mark.parametrize(
    "column",
    [
        "manifest",
        "manifest_hash",
        "dataset_version_id",
        "idempotency_key",
        "created_at",
    ],
)
def test_frozen_experiment_columns_abort_update(db, column):
    """Changing a frozen experiment column (manifest, hash, dataset version, idempotency key, created_at) aborts as immutable."""
    conn, _ = db
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        conn.execute(f"UPDATE experiments SET {column} = 'other' WHERE id = 'e1'")


def test_experiment_status_updates_but_cannot_be_deleted(db):
    """status, cancel_requested and finished_at update; DELETE aborts."""
    conn, _ = db
    conn.execute(
        "UPDATE experiments SET status = 'queued', cancel_requested = 1, "
        "finished_at = 'now' WHERE id = 'e1'"
    )
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        conn.execute("DELETE FROM experiments WHERE id = 'e1'")


@pytest.mark.parametrize("table", ["experiment_variants", "experiment_events"])
@pytest.mark.parametrize(
    "stmt",
    [
        "UPDATE {t} SET {col} = {col}",
        "DELETE FROM {t}",
        "INSERT OR REPLACE INTO {t} ({sel}) SELECT {sel} FROM {t}",
    ],
    ids=["update", "delete", "replace"],
)
def test_variants_and_events_are_write_once(db, table, stmt):
    """UPDATE, DELETE and INSERT OR REPLACE abort on experiment variants and events."""
    conn, _ = db
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        conn.execute(stmt.format(t=table, col=cols[0], sel=", ".join(cols)))


def _result(rid: str) -> dict:
    return {
        "id": rid,
        "evaluation_run_id": "run",
        "experiment_id": "e1",
        "experiment_variant_id": "v1",
        "repetition": 1,
        "case_id": "c1",
        "status": "pending",
        "attempt": 0,
        "attempts": [],
    }


def test_duplicate_result_insert_violates_unique_key(db):
    """The same (variant, repetition, case) twice raises IntegrityError; on_conflict_do_nothing (SQLAlchemy sqlite dialect, 2.x) inserts once."""
    _, path = db
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.begin() as c:
            c.execute(sqlalchemy.insert(EvaluationResult), _result("r1"))
            with pytest.raises(sqlalchemy.exc.IntegrityError):
                c.execute(sqlalchemy.insert(EvaluationResult), _result("r2"))
        with engine.begin() as c:
            c.execute(
                insert(EvaluationResult)
                .values(**_result("r3"))
                .on_conflict_do_nothing(
                    index_elements=["experiment_variant_id", "repetition", "case_id"]
                )
            )
            n = c.execute(
                sqlalchemy.select(sqlalchemy.func.count()).select_from(EvaluationResult)
            ).scalar()
        assert n == 1
    finally:
        engine.dispose()
