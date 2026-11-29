import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def sqlite_env(tmp_path, monkeypatch):
    """Point the app at a temp SQLite file with fresh settings and engine caches."""
    from app.db import dispose_engine

    path = tmp_path / "app.db"
    monkeypatch.setenv("SQLITE_PATH", str(path))
    get_settings.cache_clear()
    dispose_engine()
    yield path
    dispose_engine()
    get_settings.cache_clear()
