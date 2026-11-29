import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import api, app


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
def kb_client(sqlite_env, storage_root, alembic):
    """TestClient over a temp file DB and storage root, migrated to head (no services)."""
    assert alembic(sqlite_env, "upgrade", "head").returncode == 0
    return TestClient(app)


@pytest.fixture
def storage_root(tmp_path, monkeypatch) -> Path:
    """A temp STORAGE_ROOT wired into the settings."""
    root = tmp_path / "storage"
    monkeypatch.setenv("STORAGE_ROOT", str(root))
    get_settings.cache_clear()
    return root


@pytest.fixture
def make_kb(kb_client):
    """Create a knowledge base; returns its id."""
    return lambda name="Papers": kb_client.post(
        "/api/v1/knowledge-bases", json={"name": name}
    ).json()["id"]
