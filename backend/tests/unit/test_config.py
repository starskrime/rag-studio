import json
import logging
from logging.config import dictConfig

import pytest
from celery.signals import setup_logging
from pydantic import ValidationError
from uvicorn.config import LOGGING_CONFIG

from app.config import Settings, get_settings, log_startup_summary
from app.worker import celery_app  # noqa: F401  (connects the setup_logging handler)


def test_secret_not_in_repr_or_startup_log(monkeypatch, caplog):
    """The API key never shows in repr, the startup summary or logs."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    settings = get_settings()
    assert settings.openai_api_key.get_secret_value() == "sk-test-123"
    assert "sk-test-123" not in repr(settings)

    with caplog.at_level(logging.INFO):
        log_startup_summary(settings)
    assert "app_env" in caplog.text
    assert "sk-test-123" not in caplog.text


@pytest.mark.parametrize("name", ["redact-test", "celery.app.trace", "uvicorn.access"])
def test_every_logger_is_json_and_redacted(capsys, name):
    """App, Celery and uvicorn loggers all emit JSON lines with sk- tokens redacted."""
    dictConfig(LOGGING_CONFIG)  # uvicorn's own handlers, as at server start
    setup_logging.send(sender=None)
    logging.getLogger(name).info("calling with sk-test-123 now")
    line = json.loads(capsys.readouterr().err)
    assert line["message"] == "calling with [REDACTED] now"
    assert line["logger"] == name


@pytest.mark.parametrize("switch", ["RAG_FAKE_AI", "RAG_TEST_STAGES"])
def test_test_switches_refused_outside_test_env(monkeypatch, switch):
    """Test-only switches make Settings fail unless APP_ENV is test."""
    monkeypatch.setenv(switch, "1")
    monkeypatch.setenv("APP_ENV", "development")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.setenv("APP_ENV", "test")
    assert Settings().app_env == "test"


def test_pipeline_settings_defaults(monkeypatch):
    """Model ids, concurrency and render-dpi caps and the git revision have defaults."""
    for name in ("OPENAI_CHAT_MODEL", "OPENAI_EMBEDDING_MODEL", "GIT_REVISION"):
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=None)
    assert s.openai_chat_model == "gpt-6.2-astra"
    assert s.openai_embedding_model == "text-embedding-3-small"
    assert (s.max_concurrency, s.max_render_dpi, s.git_revision) == (16, 300, "unknown")
