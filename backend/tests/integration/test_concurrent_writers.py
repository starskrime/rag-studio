import os
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

import pytest

URL = "/api/v1/knowledge-bases"
WRITER = Path(__file__).with_name("_writer.py")
FAST_FAIL = {"SQLITE_BUSY_TIMEOUT_MS": "200", "DB_WRITE_RETRIES": "2"}


@pytest.fixture
def fast_fail(monkeypatch):
    """Shorten the busy timeout and retries for the app and its subprocesses."""
    for key, value in FAST_FAIL.items():
        monkeypatch.setenv(key, value)


def _writer(db_path, *args):
    """Start the writer script; it prints `ready`, then waits for a line on stdin."""
    backend = Path(__file__).resolve().parents[2]
    proc = subprocess.Popen(
        [sys.executable, str(WRITER), str(db_path), *args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": str(backend)},
    )
    assert proc.stdout.readline().strip() == "ready"
    return proc


def _hold_lock(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)
    conn.execute("BEGIN IMMEDIATE")
    return conn


def test_two_processes_200_inserts_each_lose_nothing(kb_client, sqlite_env):
    """AC11: two real processes insert 200 rows each; all 400 land, no lock errors."""
    procs = [_writer(sqlite_env, "insert", prefix, "200") for prefix in ("a", "b")]
    for proc in procs:
        proc.stdin.write("go\n")
        proc.stdin.flush()
    results = [proc.communicate(timeout=120) for proc in procs]
    assert [proc.returncode for proc in procs] == [0, 0]
    assert all("database is locked" not in stderr for _, stderr in results)
    assert kb_client.get(URL, params={"limit": 1}).json()["total"] == 400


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
