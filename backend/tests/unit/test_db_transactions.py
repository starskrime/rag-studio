import pytest
from sqlalchemy import event, text

from app.db import get_engine, session_scope


def _logged(engine):
    statements: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def _log(conn, cursor, statement, *_):
        statements.append(statement)

    return statements


def test_write_scope_emits_begin_immediate_and_read_scope_plain_begin(sqlite_env):
    """The write option is set before the begin event, so only writes lock early."""
    statements = _logged(get_engine())
    with session_scope(write=True) as session:
        session.execute(text("SELECT 1"))
    assert statements[0] == "BEGIN IMMEDIATE"
    statements.clear()
    with session_scope() as session:
        session.execute(text("SELECT 1"))
    assert statements[0] == "BEGIN"


def test_exception_rolls_back_write_scope(sqlite_env):
    """An error inside a write scope discards its changes."""
    with session_scope(write=True) as session:
        session.execute(text("CREATE TABLE t (id INTEGER)"))
    with pytest.raises(RuntimeError), session_scope(write=True) as session:
        session.execute(text("INSERT INTO t VALUES (1)"))
        raise RuntimeError("boom")
    with session_scope() as session:
        assert session.execute(text("SELECT count(*) FROM t")).scalar() == 0


def test_read_scope_does_not_block_writer(sqlite_env, monkeypatch):
    """Under WAL a write commits while a read transaction is open."""
    monkeypatch.setenv("SQLITE_BUSY_TIMEOUT_MS", "500")
    from app.config import get_settings

    get_settings.cache_clear()
    with session_scope(write=True) as session:
        session.execute(text("CREATE TABLE t (id INTEGER)"))
    with session_scope() as reader:
        assert reader.execute(text("SELECT count(*) FROM t")).scalar() == 0
        with session_scope(write=True) as writer:
            writer.execute(text("INSERT INTO t VALUES (1)"))
        assert reader.execute(text("SELECT count(*) FROM t")).scalar() == 0
    with session_scope() as session:
        assert session.execute(text("SELECT count(*) FROM t")).scalar() == 1
