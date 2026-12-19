from functools import lru_cache
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Gitlee API"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "gitlee"
    postgres_password: str = "gitlee"
    postgres_db: str = "gitlee"
    database_url: str | None = None
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None

    # External Provider Integrations (Phase 1A foundation)
    github_api_base_url: str = "https://api.github.com"
    github_token: str | None = None
    leetcode_graphql_url: str = "https://leetcode.com/graphql"
    integration_timeout_seconds: float = 10.0
    integration_max_retries: int = 2
    cache_default_ttl_seconds: int = 900

    @computed_field
    @property
    def async_database_url(self) -> str:
        """Return the SQLAlchemy asyncpg connection URL."""
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field
    @property
    def resolved_celery_broker_url(self) -> str:
        """Return the Celery broker URL, defaulting to Redis DB 1."""
        if self.celery_broker_url:
            return self.celery_broker_url
        return self._replace_redis_db(self.redis_url, 1)

    @computed_field
    @property
    def resolved_celery_result_backend(self) -> str:
        """Return the Celery result backend URL, defaulting to Redis DB 2."""
        if self.celery_result_backend:
            return self.celery_result_backend
        return self._replace_redis_db(self.redis_url, 2)

    @staticmethod
    def _replace_redis_db(url: str, db_index: int) -> str:
        base, _, tail = url.rpartition("/")
        if base and tail.isdigit():
            return f"{base}/{db_index}"
        return f"{url.rstrip('/')}/{db_index}"


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()
