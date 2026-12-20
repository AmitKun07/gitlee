from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, computed_field, field_validator, model_validator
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
    app_version: str = "1.0.0"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    log_format: Literal["auto", "console", "json"] = "auto"

    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    gitlee_trusted_proxy_headers: bool = False
    gitlee_metrics_enabled: bool = True
    gitlee_error_tracking_dsn: SecretStr | None = None

    # Security & Rate Limiting
    gitlee_allow_private_provider_hosts: bool = False
    gitlee_allow_private_ai_hosts: bool = True
    gitlee_api_rate_limit_enabled: bool = True
    gitlee_api_rate_limit_requests_per_minute: int = 120
    gitlee_sync_rate_limit_per_minute: int = 12
    gitlee_session_create_rate_limit_per_minute: int = 30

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

    # AI Developer Coach (Phase 1C.6 — disabled by default)
    gitlee_ai_enabled: bool = False
    gitlee_ai_provider: Literal["mock", "ollama", "openai_compatible"] = "mock"
    gitlee_ai_model: str = "qwen2.5:7b-instruct"
    gitlee_ai_base_url: str = "http://localhost:11434"
    gitlee_ai_api_key: SecretStr | None = None
    gitlee_ai_timeout_seconds: float = 60.0
    gitlee_ai_max_context_tokens: int = 12000
    gitlee_ai_max_input_chars: int = 2000
    gitlee_ai_max_history_messages: int = 20
    gitlee_ai_rate_limit_requests_per_minute: int = 30

    # Anonymous Browser Sessions
    gitlee_session_cookie_name: str = "gitlee_session"
    gitlee_session_ttl_hours: int = 168
    gitlee_session_max_lifetime_days: int = 30
    gitlee_session_cookie_secure: bool | None = None
    gitlee_session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    gitlee_session_last_seen_throttle_seconds: int = 300
    gitlee_session_max_profiles: int = 10
    gitlee_session_max_provider_links: int = 20

    @computed_field
    @property
    def resolved_session_cookie_secure(self) -> bool:
        """Use Secure cookie automatically in production unless explicitly overridden."""
        if self.gitlee_session_cookie_secure is not None:
            return self.gitlee_session_cookie_secure
        return self.environment == "production"

    @field_validator("gitlee_ai_api_key", "gitlee_error_tracking_dsn", mode="before")
    @classmethod
    def _empty_secret_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate_security_invariants(self) -> "Settings":
        if self.gitlee_session_ttl_hours > self.gitlee_session_max_lifetime_days * 24:
            raise ValueError(
                "gitlee_session_ttl_hours must not exceed gitlee_session_max_lifetime_days * 24"
            )
        if (
            self.gitlee_session_cookie_samesite == "none"
            and not self.resolved_session_cookie_secure
        ):
            raise ValueError("SameSite=none session cookies require Secure=true")
        if self.environment == "production":
            if any(origin.strip() == "*" for origin in self.cors_origins):
                raise ValueError("Wildcard CORS origins ('*') are forbidden in production")
            if self.debug:
                raise ValueError("DEBUG=true is forbidden in production")
        return self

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
