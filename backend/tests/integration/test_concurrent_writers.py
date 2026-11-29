import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest

URL = "/api/v1/knowledge-bases"
BACKEND = Path(__file__).resolve().parents[2]
WRITER = Path(__file__).with_name("_writer.py")
N = 150
FAST_FAIL = {"SQLITE_BUSY_TIMEOUT_MS": "200", "DB_WRITE_RETRIES": "2"}


@pytest.fixture
def fast_fail(monkeypatch):
    """Shorten the busy timeout and retries for the app and its subprocesses."""
    for key, value in FAST_FAIL.items():
        monkeypatch.setenv(key, value)


def _writer(db_path, *args):
    """Start the writer script; it prints `ready`, then waits for a line on stdin."""
    proc = subprocess.Popen(
        [sys.executable, str(WRITER), str(db_path), *args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": str(BACKEND)},
    )
    assert proc.stdout.readline().strip() == "ready"
    return proc


def _hold_lock(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)
    conn.execute("BEGIN IMMEDIATE")
    return conn


def test_api_and_worker_processes_write_concurrently_without_loss(
    sqlite_env, storage_root, alembic
):
    """AC11: a running API takes concurrent POSTs while a worker-like process writes."""
    assert alembic(sqlite_env, "upgrade", "head").returncode == 0
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base = f"http://127.0.0.1:{port}/api/v1"
    api = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
        cwd=BACKEND,
        env={
            **os.environ,
            "SQLITE_PATH": str(sqlite_env),
            # The lifespan sweep writes under STORAGE_ROOT; `examples` lives at the repo root.
            "STORAGE_ROOT": str(storage_root),
            "PYTHONPATH": str(BACKEND.parent),
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            try:
                if httpx.get(f"{base}/health").status_code == 200:
                    break
            except httpx.TransportError:
                time.sleep(0.1)
        worker = _writer(sqlite_env, "insert", "worker", str(N))
        worker.stdin.write("go\n")
        worker.stdin.flush()

        def post(i: int) -> int:
            return httpx.post(
                f"{base}/knowledge-bases", json={"name": f"api-{i}"}, timeout=60
            ).status_code

        api_start = time.time()
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(post, range(N)))
        api_end = time.time()
        out, err = worker.communicate(timeout=120)
        total = httpx.get(f"{base}/knowledge-bases", params={"limit": 1}).json()[
            "total"
        ]
    finally:
        api.terminate()
        api.wait(timeout=10)
    worker_start, worker_end = map(float, out.split()[-2:])
    assert worker.returncode == 0, err
    assert statuses == [201] * N
    assert total == 2 * N
    assert max(api_start, worker_start) < min(
        api_end, worker_end
    )  # the writes overlapped


def test_held_lock_gives_503_with_retry_after_then_succeeds_after_release(
    fast_fail, kb_client, sqlite_env
):
    """AC10: a held write lock answers 503 database_busy, then the same POST works."""
    lock = _hold_lock(sqlite_env)
    try:
        r = kb_client.post(URL, json={"name": "Papers"})
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "database_busy"
        assert r.headers["Retry-After"] == "1"
    finally:
        lock.rollback()
        lock.close()
    assert kb_client.get(URL).json()["total"] == 0
    assert kb_client.post(URL, json={"name": "Papers"}).status_code == 201


def test_killed_writer_leaves_no_partial_row_and_db_is_readable(kb_client, sqlite_env):
    """SIGKILL inside an open write transaction rolls back; the DB still serves reads."""
    proc = _writer(sqlite_env, "hold")
    proc.kill()
    proc.communicate()
    assert proc.returncode < 0
    r = kb_client.get(URL)
    assert r.status_code == 200
    assert r.json()["total"] == 0
    assert kb_client.post(URL, json={"name": "After"}).status_code == 201


def test_patch_waits_for_a_short_lock_and_succeeds(fast_fail, kb_client, sqlite_env):
    """A lock released after 100 ms (timeout 200 ms) does not fail a PATCH."""
    created = kb_client.post(URL, json={"name": "Papers"}).json()
    lock = _hold_lock(sqlite_env)
    release = threading.Timer(0.1, lock.rollback)
    release.start()
    r = kb_client.patch(f"{URL}/{created['id']}", json={"name": "Renamed"})
    release.join()
    lock.close()
    assert r.status_code == 200
    assert r.json()["name"] == "Renamed"
