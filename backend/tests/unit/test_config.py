import logging

import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings, log_startup_summary
from app.logging import configure_logging


def test_secret_not_in_repr_or_startup_log(monkeypatch, caplog):
    """The API key never shows in repr, the startup summary, a ready-style body or logs."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    settings = get_settings()
    assert settings.openai_api_key.get_secret_value() == "sk-test-123"
    assert "sk-test-123" not in repr(settings)

    with caplog.at_level(logging.INFO):
        log_startup_summary(settings)
    assert "app_env" in caplog.text
    assert "sk-test-123" not in caplog.text

    body = {"status": "ok", "config": settings.model_dump(mode="json")}
    assert "sk-test-123" not in str(body)


def test_redaction_filter_masks_keys(capsys):
    """The logging filter rewrites sk- tokens to [REDACTED] in emitted JSON lines."""
    configure_logging("INFO")
    logging.getLogger("redact-test").info("calling with sk-test-123 now")
    out = capsys.readouterr().err
    assert "[REDACTED]" in out
    assert "sk-test-123" not in out


@pytest.mark.parametrize("switch", ["RAG_FAKE_AI", "RAG_TEST_STAGES"])
def test_test_switches_refused_outside_test_env(monkeypatch, switch):
    """Test-only switches make Settings fail unless APP_ENV is test."""
    monkeypatch.setenv(switch, "1")
    monkeypatch.setenv("APP_ENV", "development")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.setenv("APP_ENV", "test")
    assert Settings().app_env == "test"
