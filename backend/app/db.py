import random
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_LOCK_MESSAGES = ("database is locked", "database table is locked")


class DatabaseBusy(Exception):
    """The SQLite file stayed locked through every retry."""


def _build_engine(path: str) -> Engine:
    settings = get_settings()
    # isolation_level=None stops pysqlite from emitting its own BEGIN; `begin` below does.
    engine = create_engine(
        f"sqlite:///{path}",
        isolation_level=None,
        connect_args={"timeout": settings.sqlite_busy_timeout_ms / 1000},
        pool_size=5,
        max_overflow=5,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):
        # Autocommit here: the foreign_keys pragma is a no-op inside a transaction.
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute(f"PRAGMA busy_timeout={settings.sqlite_busy_timeout_ms}")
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
    get_engine().dispose()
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


def get_write_session() -> Iterator[Session]:
    with session_scope(write=True) as session:
        yield session


def write_with_retry[T](
    fn: Callable[[Session], T], *, attempts: int | None = None
) -> T:
    """Run fn in a fresh write transaction, retrying lock errors with bounded backoff."""
    attempts = attempts or get_settings().db_write_retries
    for n in range(attempts):
        try:
            with session_scope(write=True) as session:
                return fn(session)
        except OperationalError as exc:
            if not any(m in str(exc.orig) for m in _LOCK_MESSAGES):
                raise
            if n < attempts - 1:
                time.sleep(min(0.05 * 2**n, 1.0) + random.uniform(0, 0.05))
    raise DatabaseBusy(f"database still locked after {attempts} attempts")


def check_sqlite(path: str) -> tuple[bool, str]:
    """Readiness probe: reachable, pragmas applied, schema at the migration head."""
    if not Path(path).exists():
        return False, "database file missing"
    config = Config(str(_BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    head = ScriptDirectory.from_config(config).get_current_head()
    engine = _build_engine(path)
    try:
        with engine.connect() as conn:
            foreign_keys = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
            journal_mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
            revision = MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()
    if revision != head:
        return False, f"revision {revision or 'none'} != head {head}"
    if foreign_keys != 1:
        return False, "foreign_keys off"
    if journal_mode != "wal":
        return False, f"journal_mode {journal_mode}"
    return True, f"revision {head}, wal"
