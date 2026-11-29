import asyncio
import logging
import os
import socket
import tempfile
from pathlib import Path
from typing import Annotated, Literal

import chromadb
import redis
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import create_engine

from app.config import Settings, get_settings
from app.db import get_engine
from app.worker import celery_app

log = logging.getLogger(__name__)
router = APIRouter()

CHECK_TIMEOUT = 5.0


class Check(BaseModel):
    ok: bool
    detail: str | None = None


class ReadyResponse(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, Check]


def check_redis(url: str) -> Check:
    client = redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1)
    try:
        client.ping()
        return Check(ok=True)
    finally:
        client.close()


def check_chroma(host: str, port: int) -> Check:
    # The raw client has no connect timeout, so probe the socket first.
    try:
        socket.create_connection((host, port), timeout=1).close()
    except TimeoutError:
        return Check(ok=False, detail="connect timed out after 1s")
    chromadb.HttpClient(host=host, port=port).heartbeat()
    return Check(ok=True)


def check_storage(root: str) -> Check:
    os.makedirs(root, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=root, prefix=".ready-"):
        pass
    return Check(ok=True)


def check_sqlite(path: str) -> Check:
    """Read the file as it is: revision at head, WAL on; then the app engine's pragmas."""
    if not Path(path).exists():
        return Check(ok=False, detail="database file missing")
    backend = Path(__file__).resolve().parents[2]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    head = ScriptDirectory.from_config(config).get_current_head()
    # A plain read-only engine: no connect listener, so probing never converts the file.
    probe = create_engine(f"sqlite:///file:{path}?mode=ro&uri=true")
    try:
        with probe.connect() as conn:
            revision = MigrationContext.configure(conn).get_current_revision()
            journal_mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
    finally:
        probe.dispose()
    if revision != head:
        return Check(ok=False, detail=f"revision {revision or 'none'} != head {head}")
    if journal_mode != "wal":
        return Check(ok=False, detail=f"journal_mode {journal_mode}")
    # foreign_keys is per connection: this proves the engine requests use enables it.
    with get_engine().connect() as conn:
        if conn.exec_driver_sql("PRAGMA foreign_keys").scalar() != 1:
            return Check(ok=False, detail="foreign_keys off")
    return Check(ok=True, detail=f"revision {head}, wal")


def check_worker(redis_url: str) -> Check:
    with celery_app.connection_for_read(redis_url, connect_timeout=1) as conn:
        conn.ensure_connection(max_retries=1, timeout=2)
        replies = celery_app.control.ping(timeout=1.0, connection=conn)
    if not replies:
        return Check(ok=False, detail="no worker replied to ping")
    return Check(ok=True)


async def _run(name: str, fn, *args) -> Check:
    """Run a blocking check off the loop; any failure becomes a failed Check."""
    try:
        return await asyncio.wait_for(asyncio.to_thread(fn, *args), CHECK_TIMEOUT)
    except TimeoutError:
        return Check(ok=False, detail=f"check exceeded the {CHECK_TIMEOUT:g}s cap")
    except Exception as exc:  # noqa: BLE001 - one failure must not hide the others
        log.warning("ready check %s failed: %s", name, exc)
        return Check(ok=False, detail=f"{type(exc).__name__}: {exc}"[:200])


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/ready", response_model=ReadyResponse)
async def ready(settings: Annotated[Settings, Depends(get_settings)]):
    checks = {
        "redis": _run("redis", check_redis, settings.redis_url),
        "chroma": _run(
            "chroma", check_chroma, settings.chroma_host, settings.chroma_port
        ),
        "storage": _run("storage", check_storage, settings.storage_root),
        "sqlite": _run("sqlite", check_sqlite, settings.sqlite_path),
        "worker": _run("worker", check_worker, settings.redis_url),
    }
    results = dict(zip(checks, await asyncio.gather(*checks.values()), strict=True))
    body = ReadyResponse(
        status="ok" if all(r.ok for r in results.values()) else "degraded",
        checks=results,
    )
    return JSONResponse(
        body.model_dump(),
        status_code=200 if body.status == "ok" else 503,
        headers={"Cache-Control": "no-store"},
    )
