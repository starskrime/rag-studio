import logging
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    openai_api_key: SecretStr = SecretStr("")
    openai_chat_model: str = "gpt-6.2-astra"
    openai_embedding_model: str = "text-embedding-3-small"
    storage_root: str = "/data/storage"
    redis_url: str = "redis://redis:6379/0"
    chroma_host: str = "chroma"
    chroma_port: int = 8000
    chroma_database: str = "default_database"  # chromadb's default
    cors_origins: str = "http://localhost:3000"
    log_level: str = "INFO"
    sqlite_path: str = "/data/app.db"
    sqlite_busy_timeout_ms: int = 30000
    db_write_retries: int = 5
    max_upload_mb: int = 50
    max_pdf_pages: int = 200
    prompt_template_max_chars: int = 20000
    max_concurrency: int = 16
    vector_list_max_limit: int = 200
    chat_delta_flush_ms: int = 100
    chat_max_message_chars: int = 4000
    chat_max_concurrent_generations: int = 4
    rewrite_timeout_s: int = 30
    rewrite_query_max_chars: int = 500
    projection_max_points: int = 2000
    search_top_k_max: int = 50
    hf_token: SecretStr = SecretStr("")
    hf_models_dir: str = "/hf_models"
    local_embeddings_url: str = "http://embeddings:80"
    local_models_max_gb: int = 10
    local_models_min_free_gb: int = 5
    # Per client host and minute: reads, writes, and paid or CPU-heavy POSTs (app/limits.py).
    rate_limit_read_per_min: int = Field(600, gt=0)
    rate_limit_write_per_min: int = Field(120, gt=0)
    rate_limit_expensive_per_min: int = Field(20, gt=0)
    max_json_body_bytes: int = Field(1_048_576, gt=0)
    dataset_max_cases: int = 500
    dataset_import_max_bytes: int = 2_097_152
    ingestion_matrix_max_runs: int = 8
    experiment_max_variants: int = 12
    experiment_max_result_rows: int = 5000
    experiment_max_concurrency: int = 4
    experiment_case_timeout_s: int = 120
    evidence_min_bbox_overlap: float = Field(0.5, ge=0, le=1)
    max_render_dpi: int = 300
    pipeline_stage_max_attempts: int = 3
    pipeline_backoff_base_s: float = 2
    pipeline_backoff_cap_s: float = 60
    pipeline_heartbeat_interval_s: float = 10
    pipeline_stale_run_s: float = 60
    pipeline_outbox_grace_s: float = 10
    pipeline_run_max_attempts: int = 3
    pipeline_max_run_s: int = 14400
    partition_timeout_s: int = 1800
    max_crop_pixels: int = 25_000_000
    # Must exceed pipeline_max_run_s, or Redis redelivers a task that is still running.
    celery_visibility_timeout_s: int = 15000
    pipeline_reconcile_interval_s: float = 15
    pipeline_sse_poll_s: float = 0.5
    worker_concurrency: int = 2
    worker_max_memory_kb: int = 1500000
    git_revision: str = "unknown"
    # Test-only switches; refused outside APP_ENV=test.
    rag_fake_ai: bool = False
    rag_test_stages: bool = False

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @model_validator(mode="after")
    def _test_switches_only_in_test(self):
        if (self.rag_fake_ai or self.rag_test_stages) and self.app_env != "test":
            raise ValueError("RAG_FAKE_AI and RAG_TEST_STAGES require APP_ENV=test")
        return self

    @model_validator(mode="after")
    def _stale_window_covers_heartbeats(self):
        if self.pipeline_stale_run_s < 3 * self.pipeline_heartbeat_interval_s:
            raise ValueError(
                "PIPELINE_STALE_RUN_S must be >= 3 x the heartbeat interval"
            )
        if not 0 < self.partition_timeout_s < self.pipeline_max_run_s:
            raise ValueError(
                "PARTITION_TIMEOUT_S must be positive and below PIPELINE_MAX_RUN_S"
            )
        if self.celery_visibility_timeout_s <= self.pipeline_max_run_s:
            raise ValueError(
                "CELERY_VISIBILITY_TIMEOUT_S must exceed PIPELINE_MAX_RUN_S"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


def log_startup_summary(settings: Settings) -> None:
    """Log the config without the API key (only whether one is set)."""
    redis = urlsplit(settings.redis_url)  # host only: the URL may hold a password
    log.info(
        "config app_env=%s storage_root=%s redis=%s chroma=%s:%s cors=%s "
        "openai_key_set=%s fake_ai=%s",
        settings.app_env,
        settings.storage_root,
        f"{redis.hostname}:{redis.port}",
        settings.chroma_host,
        settings.chroma_port,
        settings.cors_origins,
        bool(settings.openai_api_key.get_secret_value()),
        settings.rag_fake_ai,
    )
