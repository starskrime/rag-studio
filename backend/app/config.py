import logging
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, model_validator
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
    cors_origins: str = "http://localhost:3000"
    log_level: str = "INFO"
    sqlite_path: str = "/data/app.db"
    sqlite_busy_timeout_ms: int = 30000
    db_write_retries: int = 5
    max_upload_mb: int = 50
    max_pdf_pages: int = 200
    prompt_template_max_chars: int = 20000
    max_concurrency: int = 16
    max_render_dpi: int = 300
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
