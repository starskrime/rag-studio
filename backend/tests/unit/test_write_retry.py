import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import db
from app.db import DatabaseBusy, session_scope, write_with_retry


def _locked(msg: str = "database is locked") -> OperationalError:
    return OperationalError("stmt", {}, Exception(msg))


@pytest.fixture
def delays(monkeypatch):
    collected: list[float] = []
    monkeypatch.setattr(db.time, "sleep", collected.append)
    return collected


@pytest.mark.parametrize("msg", ["database is locked", "database table is locked"])
def test_retries_only_lock_errors(sqlite_env, delays, msg):
    """Both lock messages are retried until fn succeeds."""
    calls = []

    def fn(session):
        calls.append(1)
        if len(calls) < 3:
            raise _locked(msg)
        return "done"

    assert write_with_retry(fn) == "done"
    assert len(calls) == 3


def test_other_operational_errors_are_raised_unchanged(sqlite_env, delays):
    """A non-lock OperationalError is not retried."""
    calls = []

    def fn(session):
        calls.append(1)
        raise OperationalError("stmt", {}, Exception("no such table"))

    with pytest.raises(OperationalError, match="no such table"):
        write_with_retry(fn)
    assert len(calls) == 1
    assert delays == []


def test_backoff_is_bounded(sqlite_env, delays):
    """Each sleep is the capped exponential step plus at most 50 ms of jitter."""

    def fn(session):
        raise _locked()

    with pytest.raises(DatabaseBusy):
        write_with_retry(fn, attempts=8)
    assert len(delays) == 7
    for n, delay in enumerate(delays):
        base = min(0.05 * 2**n, 1.0)
        assert base <= delay <= base + 0.05


def test_each_attempt_is_a_fresh_transaction(sqlite_env, delays):
    """Every attempt gets a new session, and a failed attempt's writes are gone."""
    with session_scope(write=True) as session:
        session.execute(text("CREATE TABLE t (id INTEGER)"))
    sessions, seen = [], []

    def fn(session):
        sessions.append(session)
        seen.append(session.execute(text("SELECT count(*) FROM t")).scalar())
        session.execute(text("INSERT INTO t VALUES (1)"))
        if len(sessions) == 1:
            raise _locked()

    write_with_retry(fn)
    assert sessions[0] is not sessions[1]
    assert seen == [0, 0]
    with session_scope() as session:
        assert session.execute(text("SELECT count(*) FROM t")).scalar() == 1


def test_raises_database_busy_after_last_attempt(sqlite_env, delays):
    """After the final locked attempt the caller gets DatabaseBusy."""
    calls = []

    def fn(session):
        calls.append(1)
        raise _locked()

    with pytest.raises(DatabaseBusy):
        write_with_retry(fn, attempts=3)
    assert len(calls) == 3
