import json
import logging
from logging.config import dictConfig

import pytest
from celery.signals import setup_logging
from pydantic import ValidationError
from uvicorn.config import LOGGING_CONFIG

from app.config import Settings, get_settings, log_startup_summary
from app.worker import celery_app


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
    """App, Celery and uvicorn loggers all emit JSON lines with sk- and hf_ tokens redacted."""
    dictConfig(LOGGING_CONFIG)  # uvicorn's own handlers, as at server start
    setup_logging.send(sender=None)
    logging.getLogger(name).info("calling with sk-test-123 and hf_abcDEF123 now")
    line = json.loads(capsys.readouterr().err)
    assert line["message"] == "calling with [REDACTED] and [REDACTED] now"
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


def test_stale_threshold_must_cover_three_heartbeats():
    """A stale-run window shorter than 3 heartbeats would reap healthy runs."""
    with pytest.raises(ValidationError):
        Settings(pipeline_heartbeat_interval_s=10, pipeline_stale_run_s=29)
    Settings(pipeline_heartbeat_interval_s=10, pipeline_stale_run_s=30)


def test_test_stages_switch_only_in_test_env():
    """RAG_TEST_STAGES is refused outside APP_ENV=test and accepted inside it."""
    with pytest.raises(ValidationError):
        Settings(app_env="production", rag_test_stages=True)
    assert Settings(app_env="test", rag_test_stages=True).rag_test_stages


def test_celery_conf_reads_the_pipeline_settings():
    """Visibility, time limits and publish retries come from settings, not constants."""
    s, conf = get_settings(), celery_app.conf
    assert (
        conf.broker_transport_options["visibility_timeout"]
        == s.celery_visibility_timeout_s
    )
    assert s.celery_visibility_timeout_s > s.pipeline_max_run_s
    assert conf.task_time_limit == s.pipeline_max_run_s
    assert conf.task_soft_time_limit == s.pipeline_max_run_s - 60
    assert conf.task_publish_retry_policy["max_retries"] <= 3


def test_partition_timeout_must_be_positive_and_below_the_run_limit():
    """A partition timeout of zero or beyond the run limit could never fire usefully."""
    assert Settings(_env_file=None).max_crop_pixels == 25_000_000
    for bad in (0, 14400):
        with pytest.raises(ValidationError):
            Settings(partition_timeout_s=bad)


def test_chat_settings_defaults():
    """The chat ceilings default to the spec values (100 ms flush, 4000 chars, 4 generations)."""
    s = Settings()
    assert (s.chat_delta_flush_ms, s.chat_max_message_chars) == (100, 4000)
    assert s.chat_max_concurrent_generations == 4


def test_dataset_limits_defaults():
    """The dataset case cap and import size cap have their documented defaults."""
    settings = Settings(_env_file=None)
    assert settings.dataset_max_cases == 500
    assert settings.dataset_import_max_bytes == 2_097_152


def test_experiment_limits_defaults():
    """The experiment and ingestion-matrix caps have their documented defaults."""
    s = Settings(_env_file=None)
    assert (s.ingestion_matrix_max_runs, s.experiment_max_variants) == (8, 12)
    assert (s.experiment_max_result_rows, s.experiment_max_concurrency) == (5000, 4)
    assert s.experiment_case_timeout_s == 120


def test_evidence_min_bbox_overlap_default_and_bounds():
    """The anchor-coverage overlap threshold defaults to 0.5 and rejects values above 1."""
    assert Settings(_env_file=None).evidence_min_bbox_overlap == 0.5
    with pytest.raises(ValidationError):
        Settings(_env_file=None, evidence_min_bbox_overlap=1.5)


def test_request_limit_defaults_and_bounds():
    """The limiter classes and the JSON cap have defaults; zero is refused."""
    s = Settings(_env_file=None)
    assert (s.rate_limit_read_per_min, s.rate_limit_write_per_min) == (600, 120)
    assert (s.rate_limit_expensive_per_min, s.max_json_body_bytes) == (20, 1_048_576)
    for name in (
        "rate_limit_read_per_min",
        "rate_limit_write_per_min",
        "rate_limit_expensive_per_min",
        "max_json_body_bytes",
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **{name: 0})
