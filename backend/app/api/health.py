import asyncio
import logging
import os
import socket
import tempfile
from typing import Annotated, Literal

import chromadb
import redis
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.db import check_sqlite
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


def check_database(path: str) -> Check:
    ok, detail = check_sqlite(path)
    return Check(ok=ok, detail=detail)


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
        "sqlite": _run("sqlite", check_database, settings.sqlite_path),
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
