from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

COMPOSE = (Path(__file__).resolve().parents[3] / "compose.yaml").read_text()


@pytest.mark.parametrize(
    "line",
    ["APP_ENV: ${APP_ENV:-development}", "RAG_FAKE_AI: ${RAG_FAKE_AI:-false}"],
)
def test_shipped_compose_defaults_keep_the_fake_ai_switch_off(line):
    """A plain `docker compose up` runs in development with real AI, never the fake provider."""
    assert line in COMPOSE


@pytest.mark.parametrize(
    "field",
    [
        "rate_limit_read_per_min",
        "rate_limit_write_per_min",
        "rate_limit_expensive_per_min",
        "max_json_body_bytes",
    ],
)
def test_compose_passes_the_request_limits_with_the_code_defaults(field):
    """A request limit set in `.env` reaches the API, and leaving it out keeps the default."""
    name = field.upper()
    assert f"{name}: ${{{name}:-{Settings.model_fields[field].default}}}" in COMPOSE


def test_fake_ai_without_an_app_env_is_refused(monkeypatch):
    """With APP_ENV unset (the shipped default is development) the fake-AI switch makes Settings fail."""
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("RAG_FAKE_AI", "1")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
