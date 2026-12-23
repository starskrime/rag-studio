import os
import signal
import socket
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import chromadb
import httpx
import pytest
import redis
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient

from app.ai import FakeChatModel
from app.config import Settings, get_settings
from app.db import session_scope, write_with_retry
from app.main import api, app
from app.models import (
    ConfigVersion,
    Document,
    DocumentVersion,
    IndexVariant,
    KnowledgeBase,
    RunSnapshot,
)
from app.pipeline_config import (
    latest_default_version,
    save_version,
    seed_default_profile,
)
from app.prompts import seed_prompts
from app.worker import celery_app

BACKEND = Path(__file__).resolve().parents[2]


def pytest_collection_modifyitems(items):
    # `-m integration` runs with a real key in the worker: it must not select paid live tests.
    here = os.path.dirname(__file__)
    for item in items:
        if str(item.path).startswith(here) and not item.get_closest_marker("live"):
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session", autouse=True)
def chroma_test_database():
    """Run every integration test in its own Chroma database, so the running API's reconcile pass never sees (and deletes) test collections."""
    name = "integration_tests"
    admin = chromadb.AdminClient(
        chromadb.Settings(
            chroma_api_impl="chromadb.api.fastapi.FastAPI",
            chroma_server_host=os.environ.get("CHROMA_HOST", "localhost"),
            chroma_server_http_port=int(os.environ.get("CHROMA_PORT", "8001")),
        )
    )
    if name not in {d["name"] for d in admin.list_databases()}:
        admin.create_database(name)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CHROMA_DATABASE", name)
        yield name


@pytest.fixture
def make_client(tmp_path, sqlite_env):
    """Build a TestClient whose settings point at the env services, with overrides.

    `sqlite_env` points the app engine at the same tmp_path/app.db that /ready probes.
    """
    base = {
        "redis_url": os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        "chroma_host": os.environ.get("CHROMA_HOST", "localhost"),
        "chroma_port": int(os.environ.get("CHROMA_PORT", "8001")),
        "storage_root": str(tmp_path / "storage"),
        "sqlite_path": str(tmp_path / "app.db"),
    }

    def _make(**overrides) -> TestClient:
        settings = Settings(**{**base, **overrides})
        api.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    yield _make
    api.dependency_overrides.clear()


@pytest.fixture
def alembic():
    """Run the alembic CLI against a given SQLite file; returns the CompletedProcess."""

    def _run(db_path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).resolve().parents[2],
            env={**os.environ, "SQLITE_PATH": str(db_path)},
            check=False,
            capture_output=True,
            text=True,
        )

    return _run


@pytest.fixture
def migrated_db(sqlite_env, alembic):
    """A temp SQLite file migrated to head, wired to the app engine."""
    assert alembic(sqlite_env, "upgrade", "head").returncode == 0
    return sqlite_env


@pytest.fixture
def kb_client(migrated_db, storage_root, sent):
    """TestClient over a temp file DB and storage root, migrated and seeded, broker mocked."""
    seed_prompts()
    seed_default_profile()
    return TestClient(app)


@pytest.fixture
def make_kb(kb_client):
    """Create a knowledge base; returns its id."""
    return lambda name="Papers": kb_client.post(
        "/api/v1/knowledge-bases", json={"name": name}
    ).json()["id"]


@pytest.fixture
def env(migrated_db, storage_root):
    """Seeded prompts and default config, with ten document versions v0..v9 (document n has id uuid.UUID(int=n))."""
    seed_prompts()
    seed_default_profile()
    now = datetime.now(UTC)
    with session_scope(write=True) as s:
        s.add(
            KnowledgeBase(
                id="kb", name="n", name_key="n", created_at=now, updated_at=now
            )
        )
        s.flush()
        for n in range(10):
            s.add(
                Document(
                    id=str(uuid.UUID(int=n)), knowledge_base_id="kb", filename=f"{n}.pdf", format="pdf",
                    checksum=str(n) * 32, size_bytes=1, page_count=3,
                    file_path=f"documents/{uuid.UUID(int=n)}/original.pdf", status="uploaded",
                    created_at=now, updated_at=now,
                )
            )  # fmt: skip
            s.flush()
            s.add(
                DocumentVersion(
                    id=f"v{n}", document_id=str(uuid.UUID(int=n)), version_number=1,
                    status="uploaded", created_at=now,
                )
            )  # fmt: skip
    with session_scope() as s:
        return latest_default_version(s).id


@pytest.fixture
def sent(monkeypatch):
    """Replace the broker publish with a recorder."""
    calls = []
    monkeypatch.setattr(
        celery_app, "send_task", lambda name, **kw: calls.append((name, kw))
    )
    return calls


@pytest.fixture
def other_config():
    """A function that saves a changed copy of a config version and returns its id."""

    def make(version_id: str) -> str:

        def save(s):
            v = s.get(ConfigVersion, version_id)
            eff = {**v.effective, "retrieval": {**v.effective["retrieval"], "top_k": 3}}
            return save_version(
                s, v.profile_id, effective=eff, note=None, parent_revision=v.revision
            )[0].id

        return write_with_retry(save)

    return make


@pytest.fixture
def migration_head() -> str:
    """The real alembic head, so tests do not hard-code a revision later tickets bump."""
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    return ScriptDirectory.from_config(config).get_current_head()


@pytest.fixture
def point_broker(monkeypatch):
    """Repoint this process's Celery publisher at another broker URL."""

    def point(url: str) -> None:
        monkeypatch.setattr(celery_app.conf, "broker_url", url)
        # The connection and producer pools are cached per app; a new one is built lazily.
        monkeypatch.setattr(celery_app, "_pool", None)
        monkeypatch.setattr(celery_app.amqp, "_producer_pool", None)

    return point


@pytest.fixture
def real_redis(monkeypatch, point_broker):
    """Redis DB index 9 flushed per test; the test process and subprocesses use it."""
    base = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    url = urlsplit(base)._replace(path="/9").geturl()
    monkeypatch.setenv("REDIS_URL", url)
    client = redis.Redis.from_url(url)
    client.flushdb()
    point_broker(url)
    yield client
    client.flushdb()


@pytest.fixture
def spawn(tmp_path, monkeypatch):
    """Start a real subprocess in its own process group, logging to tmp_path; killed at
    teardown. One group means a kill takes a Celery pool's children too."""
    started: list[subprocess.Popen] = []
    # The lifespan sweep imports `examples`, which lives at the repo root.
    monkeypatch.setenv("PYTHONPATH", str(BACKEND.parent))

    def start(*cmd: str, log: str) -> subprocess.Popen:
        proc = subprocess.Popen(
            [sys.executable, "-m", *cmd],
            cwd=BACKEND,
            stdout=(tmp_path / log).open("ab"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        started.append(proc)
        return proc

    yield start
    for proc in started:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()


@pytest.fixture
def start_api(spawn, sqlite_env, storage_root, alembic):
    """Migrate the test database, then start a real uvicorn process; returns its base URL."""

    def start() -> str:
        assert alembic(sqlite_env, "upgrade", "head").returncode == 0
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        spawn("uvicorn", "app.main:app", "--port", str(port), log="api.log")
        base = f"http://127.0.0.1:{port}/api/v1"
        for _ in range(100):
            try:
                if httpx.get(f"{base}/health").status_code == 200:
                    return base
            except httpx.TransportError:
                time.sleep(0.1)
        raise AssertionError("API did not start")

    return start


@pytest.fixture
def pipeline_env(monkeypatch, real_redis):
    """Short pipeline timings and test stages for the test process and its subprocesses."""
    for key, value in {
        "APP_ENV": "test",
        "RAG_TEST_STAGES": "1",
        "PIPELINE_STALE_RUN_S": "3",
        "PIPELINE_HEARTBEAT_INTERVAL_S": "1",
        "PIPELINE_OUTBOX_GRACE_S": "1",
        "PIPELINE_RECONCILE_INTERVAL_S": "1",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()


@pytest.fixture
def start_worker(spawn, tmp_path, pipeline_env):
    """Start a real `celery worker` (prefork, 2 processes); returns once it is ready."""

    def start() -> subprocess.Popen:
        log = f"worker-{len(list(tmp_path.glob('worker-*.log')))}.log"
        proc = spawn(
            "celery", "-A", "app.worker", "worker", "--pool=prefork", "--concurrency=2",
            log=log,
        )  # fmt: skip
        for _ in range(200):
            if b" ready." in (tmp_path / log).read_bytes():
                return proc
            time.sleep(0.1)
        raise AssertionError("worker did not start")

    return start


@pytest.fixture
def add_variant(migrated_db):
    """Insert an index variant row (and its KB and snapshot when missing); returns the variant id."""

    def add(variant_id: str = "iv1", kb_id: str = "kb", **fields) -> str:
        now = datetime.now(UTC)

        def insert(s):
            if s.get(KnowledgeBase, kb_id) is None:
                s.add(
                    KnowledgeBase(
                        id=kb_id,
                        name=kb_id,
                        name_key=kb_id,
                        created_at=now,
                        updated_at=now,
                    )
                )
            snapshot = RunSnapshot(
                kind="ingestion", canonical={}, hash=variant_id, created_at=now
            )
            s.add(snapshot)
            s.flush()
            s.add(IndexVariant(**{
                "id": variant_id, "knowledge_base_id": kb_id, "index_variant_key": variant_id,
                "revision": 1, "ingestion_snapshot_id": snapshot.id, "source_manifest": [],
                "source_manifest_hash": "h", "collection_name": f"idx_{variant_id}", "status": "ready",
                "embedding_model": "m", "embedding_dimensions": 8, "distance_metric": "cosine",
                "embedding_params": {}, "created_at": now, **fields,
            }))  # fmt: skip
            return variant_id

        return write_with_retry(insert)

    return add


@pytest.fixture
def model_calls(monkeypatch):
    """Every call the fake chat model receives, as `{system, user, kwargs}` with the message texts flattened."""
    calls: list[dict] = []

    def flat(message) -> str:
        c = message.content
        return c if isinstance(c, str) else "\n".join(b.get("text", "") for b in c)

    def wrap(real):
        def record(self, messages, *args, **kwargs):
            calls.append(
                {
                    "system": "\n".join(
                        flat(m) for m in messages if m.type == "system"
                    ),
                    "user": "\n".join(flat(m) for m in messages if m.type == "human"),
                    "kwargs": kwargs,
                }
            )
            return real(self, messages, *args, **kwargs)

        return record

    for name in ("_generate", "_stream"):
        monkeypatch.setattr(FakeChatModel, name, wrap(getattr(FakeChatModel, name)))
    return calls
