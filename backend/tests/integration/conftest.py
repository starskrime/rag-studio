import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db import session_scope, write_with_retry
from app.main import api, app
from app.models import ConfigVersion, Document, DocumentVersion, KnowledgeBase
from app.pipeline_config import (
    latest_default_version,
    save_version,
    seed_default_profile,
)
from app.prompts import seed_prompts
from app.worker import celery_app


def pytest_collection_modifyitems(items):
    here = os.path.dirname(__file__)
    for item in items:
        if str(item.path).startswith(here):
            item.add_marker(pytest.mark.integration)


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
def kb_client(migrated_db, storage_root):
    """TestClient over a temp file DB and storage root, migrated to head (no services)."""
    return TestClient(app)


@pytest.fixture
def make_kb(kb_client):
    """Create a knowledge base; returns its id."""
    return lambda name="Papers": kb_client.post(
        "/api/v1/knowledge-bases", json={"name": name}
    ).json()["id"]


@pytest.fixture
def env(migrated_db, storage_root):
    """Seeded prompts and default config, with ten document versions v0..v9."""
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
                    id=f"d{n}", knowledge_base_id="kb", filename=f"{n}.pdf", format="pdf",
                    checksum=str(n) * 32, size_bytes=1, page_count=3,
                    file_path=f"documents/d{n}/original.pdf", status="uploaded",
                    created_at=now, updated_at=now,
                )
            )  # fmt: skip
            s.flush()
            s.add(
                DocumentVersion(
                    id=f"v{n}", document_id=f"d{n}", version_number=1,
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
