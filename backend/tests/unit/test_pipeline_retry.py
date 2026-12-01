"""backoff_delay: bounded equal-jitter exponential delay, and the test-stage flag guard."""

import os
import subprocess
import sys

import pytest

from app.config import Settings
from app.ingestion.pipeline import backoff_delay


@pytest.mark.parametrize(("n", "ceiling"), [(1, 2), (2, 4), (3, 8), (6, 60), (20, 60)])
def test_backoff_is_within_half_to_full_delay_and_capped(n, ceiling):
    """Equal jitter keeps the wait in [d/2, d] and never above the cap."""
    for _ in range(200):
        assert ceiling / 2 <= backoff_delay(n, 2, 60) <= ceiling


def test_test_stages_are_refused_outside_the_test_environment():
    """RAG_TEST_STAGES cannot be switched on in a production environment."""
    with pytest.raises(ValueError):
        Settings(rag_test_stages=True, app_env="production")


def test_fake_stages_import_first_without_a_cycle():
    """Importing fake_stages before pipeline works (the registry import is a plain bottom import)."""
    code = "import app.ingestion.fake_stages as f, app.ingestion.pipeline as p; assert 'embed' in p.STAGES"
    env = {**os.environ, "APP_ENV": "test", "RAG_TEST_STAGES": "1"}
    subprocess.run([sys.executable, "-c", code], check=True, env=env)


def test_test_stage_wins_when_a_real_stage_module_is_imported_first():
    """Importing partition before pipeline still leaves the test stage registered, whatever the import order."""
    code = (
        "import app.ingestion.partition, app.ingestion.fake_stages as f, app.ingestion.pipeline as p;"
        " assert p.STAGES['partition'] is f.FAKE_STAGES['partition']"
    )
    env = {**os.environ, "APP_ENV": "test", "RAG_TEST_STAGES": "1"}
    subprocess.run([sys.executable, "-c", code], check=True, env=env)
