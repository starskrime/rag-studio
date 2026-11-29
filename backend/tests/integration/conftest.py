import os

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
def make_client(tmp_path):
    """Build a TestClient whose settings point at the env services, with overrides."""
    base = {
        "redis_url": os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        "chroma_host": os.environ.get("CHROMA_HOST", "localhost"),
        "chroma_port": int(os.environ.get("CHROMA_PORT", "8001")),
        "storage_root": str(tmp_path / "storage"),
    }

    def _make(**overrides) -> TestClient:
        settings = Settings(**{**base, **overrides})
        api.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    yield _make
    api.dependency_overrides.clear()
