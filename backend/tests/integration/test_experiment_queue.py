# ruff: noqa: F811
"""An experiment run end to end through the real Redis queue and a real Celery worker, fake AI only."""

import time

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from tests.integration.test_experiment_create_api import URL
from tests.integration.test_experiment_run import declare, make
from tests.integration.test_retrieval_evidence import (  # noqa: F401 (fixtures)
    embedder,
    variant,
)


@pytest.fixture
def api(env, variant, real_redis, monkeypatch):
    """The API publishing to the real broker; the worker subprocess inherits the fake-AI environment."""
    monkeypatch.setenv("RAG_FAKE_AI", "1")
    get_settings.cache_clear()
    declare(variant.id)
    return TestClient(app)


def test_run_completes_through_the_queue_and_worker(api, env, variant, start_worker):
    """DoD: create, run through the API, and the worker started from Redis finishes every row with the fake provider."""
    start_worker()
    experiment_id = make(api, env, variant, repetitions=1)
    for _ in range(300):
        detail = api.get(f"{URL}/{experiment_id}").json()
        if detail["status"] not in ("queued", "running"):
            break
        time.sleep(0.2)
    assert detail["status"] == "completed", detail["counts"]
    assert detail["counts"]["succeeded"] == detail["planned"] == 6
