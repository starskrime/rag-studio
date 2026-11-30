import random
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import ColumnElement, Engine, create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings

_LOCK_MESSAGES = ("database is locked", "database table is locked")


class DatabaseBusy(Exception):
    """The SQLite file stayed locked through every retry."""


def _build_engine(path: str) -> Engine:
    settings = get_settings()
    engine = create_engine(
        f"sqlite:///{path}",
        connect_args={"timeout": settings.sqlite_busy_timeout_ms / 1000},
        pool_size=5,
        max_overflow=5,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):
        # SQLAlchemy's recipe for SQLite: pysqlite never emits BEGIN (the `begin` event
        # below does), so the pragmas run in autocommit, where foreign_keys takes effect.
        dbapi_conn.isolation_level = None
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _begin(conn):
        # Writers take the lock up front; readers stay on their WAL snapshot.
        immediate = conn.get_execution_options().get("write")
        conn.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")

    return engine


@lru_cache
def get_engine() -> Engine:
    return _build_engine(get_settings().sqlite_path)


def dispose_engine() -> None:
    """Drop pooled connections (a forked worker must not reuse its parent's)."""
    get_engine().dispose(close=False)  # the parent still owns those sockets
    get_engine.cache_clear()


@contextmanager
def session_scope(write: bool = False) -> Iterator[Session]:
    """Commit on exit, roll back on error; `write=True` begins with BEGIN IMMEDIATE."""
    with Session(get_engine(), expire_on_commit=False) as session:
        if write:
            session.connection(execution_options={"write": True})
        yield session
        session.commit()


def get_session() -> Iterator[Session]:
    with session_scope() as session:
        yield session


def write_with_retry[T](
    fn: Callable[[Session], T], *, attempts: int | None = None
) -> T:
    """Run fn in a fresh write transaction, retrying lock errors with bounded backoff."""
    attempts = attempts or get_settings().db_write_retries
    last: OperationalError | None = None
    for n in range(attempts):
        try:
            with session_scope(write=True) as session:
                return fn(session)
        except OperationalError as exc:
            if not any(m in str(exc.orig) for m in _LOCK_MESSAGES):
                raise
            last = exc
            if n < attempts - 1:
                time.sleep(min(0.05 * 2**n, 1.0) + random.uniform(0, 0.05))
    raise DatabaseBusy(f"database still locked after {attempts} attempts") from last


def like_contains(column: ColumnElement[str], text: str) -> ColumnElement[bool]:
    """`column LIKE %text%` with `%`, `_` and `\\` in text matched literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.like(f"%{escaped}%", escape="\\")
