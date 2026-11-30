import sqlite3
import time


def test_all_checks_ok_with_real_services(make_client, alembic, tmp_path):
    """AC4: /ready reports ok for redis, chroma, storage, sqlite and worker."""
    assert alembic(tmp_path / "app.db", "upgrade", "head").returncode == 0
    r = make_client().get("/api/v1/ready")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok"
    assert set(body["checks"]) == {"redis", "chroma", "storage", "sqlite", "worker"}
    assert all(c["ok"] for c in body["checks"].values())


def test_wrong_chroma_host_gives_503_and_others_still_report(make_client):
    """AC5: a broken dependency flips /ready to 503 without hiding the others."""
    r = make_client(chroma_host="203.0.113.1", chroma_port=1).get("/api/v1/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded"
    assert body["checks"]["chroma"]["ok"] is False
    assert body["checks"]["chroma"]["detail"]
    assert body["checks"]["redis"]["ok"] is True
    assert body["checks"]["storage"]["ok"] is True


def test_unreachable_dependencies_answer_in_bounded_time(make_client):
    """RF 4: closed-port Redis and Chroma still get a prompt 503 envelope."""
    client = make_client(
        redis_url="redis://127.0.0.1:1/0", chroma_host="127.0.0.1", chroma_port=1
    )
    start = time.monotonic()
    r = client.get("/api/v1/ready")
    assert time.monotonic() - start < 10
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"]["ok"] is False
    assert body["checks"]["chroma"]["ok"] is False
    assert body["checks"]["worker"]["ok"] is False


def test_health_needs_no_dependencies(make_client):
    """/health stays 200 even when Redis and Chroma settings are broken."""
    client = make_client(
        redis_url="redis://127.0.0.1:1/0", chroma_host="127.0.0.1", chroma_port=1
    )
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_reports_sqlite_revision_and_wal(
    make_client, alembic, tmp_path, migration_head
):
    """A migrated file reports its revision and WAL mode."""
    assert alembic(tmp_path / "app.db", "upgrade", "head").returncode == 0
    checks = make_client().get("/api/v1/ready").json()["checks"]
    assert checks["sqlite"] == {
        "ok": True,
        "detail": f"revision {migration_head}, wal",
    }


def test_ready_flags_unmigrated_file(make_client, tmp_path):
    """An empty database file flips /ready to 503 naming the revision mismatch."""
    (tmp_path / "app.db").touch()
    r = make_client().get("/api/v1/ready")
    assert r.status_code == 503
    assert "!= head" in r.json()["checks"]["sqlite"]["detail"]


def test_ready_probe_does_not_convert_a_non_wal_file(make_client, alembic, tmp_path):
    """A migrated file left in rollback-journal mode fails /ready and stays that way."""
    db = tmp_path / "app.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
    for _ in range(2):
        r = make_client().get("/api/v1/ready")
        assert r.json()["checks"]["sqlite"]["detail"] == "journal_mode delete"
    with sqlite3.connect(db) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
