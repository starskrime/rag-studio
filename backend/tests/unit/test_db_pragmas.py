import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.db import get_engine


def test_every_pooled_connection_has_pragmas(sqlite_env):
    """Each of six simultaneously open connections got the connect-time pragmas."""
    engine = get_engine()
    conns = [engine.connect() for _ in range(6)]
    try:
        for conn in conns:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
            assert (
                conn.exec_driver_sql("PRAGMA busy_timeout").scalar()
                == get_settings().sqlite_busy_timeout_ms
            )
    finally:
        for conn in conns:
            conn.close()


def test_foreign_key_violation_is_rejected(sqlite_env):
    """Foreign keys are enforced: an orphan child row fails."""
    with get_engine().begin() as conn:
        conn.execute(text("CREATE TABLE parent (id TEXT PRIMARY KEY)"))
        conn.execute(
            text(
                "CREATE TABLE child (id TEXT PRIMARY KEY, "
                "parent_id TEXT NOT NULL REFERENCES parent(id))"
            )
        )
    with pytest.raises(IntegrityError), get_engine().begin() as conn:
        conn.execute(text("INSERT INTO child VALUES ('c', 'missing')"))
