import ssl
from functools import lru_cache
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import Field, SecretStr, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_asyncpg_database_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize PostgreSQL URLs (including Neon pooled/direct strings) for asyncpg.

    - Converts postgres:// or postgresql:// -> postgresql+asyncpg://
    - Translates sslmode / channel_binding query parameters into asyncpg connect_args
    - Disables asyncpg statement cache when using PgBouncer (-pooler.) endpoints
    """
    cleaned = raw_url.strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+asyncpg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+asyncpg://" + cleaned[len("postgresql://") :]

    parsed = urlparse(cleaned)
    query_items = parse_qsl(parsed.query, keep_blank_values=True)
    kept_params: list[tuple[str, str]] = []
    ssl_arg: str | ssl.SSLContext | None = None

    for key, value in query_items:
        low_key = key.lower()
        low_val = value.strip().lower()
        if low_key == "sslmode":
            if low_val in ("verify-full", "verify-ca"):
                ssl_arg = ssl.create_default_context()
            elif low_val in ("require", "prefer", "allow"):
                ssl_arg = "require"
            continue
        if low_key == "channel_binding":
            # asyncpg does not support libpq's channel_binding keyword argument
            continue
        if low_key == "ssl":
            if low_val in ("true", "1", "require"):
                ssl_arg = ssl_arg or "require"
            elif low_val == "verify-full":
                ssl_arg = ssl.create_default_context()
            continue
        kept_params.append((key, value))

    hostname = (parsed.hostname or "").lower()
    if ssl_arg is None and (hostname.endswith(".neon.tech") or hostname == "neon.tech"):
        ssl_arg = "require"

    is_pooled = "-pooler." in hostname
    normalized_url = urlunparse(
        parsed._replace(query=urlencode(kept_params, doseq=True))
    )

    extra_args: dict[str, Any] = {}
    if ssl_arg is not None:
        extra_args["ssl"] = ssl_arg
    if is_pooled:
        extra_args["statement_cache_size"] = 0

    return normalized_url, extra_args


def _is_upstash_redis_url(redis_url: str) -> bool:
    parsed = urlparse(redis_url.strip())
    hostname = (parsed.hostname or "").lower()
    return hostname == "upstash.io" or hostname.endswith(".upstash.io")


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
    gitlee_maintenance_token: SecretStr | None = None

    # PostgreSQL (local POSTGRES_* fallback + managed DATABASE_URL / DIRECT_DATABASE_URL)
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "gitlee"
    postgres_password: str = "gitlee"
    postgres_db: str = "gitlee"
    database_url: str | None = None
    direct_database_url: str | None = None
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle_seconds: int = 300
    db_pool_timeout_seconds: float = 30.0
    db_connect_timeout_seconds: float = 10.0
    db_ssl_require: bool | None = None
    db_disable_prepared_statements: bool | None = None
    db_echo: bool = False

    # Redis & Celery (local Redis or external Upstash TLS single-DB Redis)
    redis_url: str = "redis://localhost:6379/0"
    gitlee_redis_single_db: bool | None = None
    redis_socket_timeout_seconds: float = 5.0
    redis_socket_connect_timeout_seconds: float = 5.0
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None
    gitlee_celery_worker_concurrency: int = 1
    gitlee_celery_beat_enabled: bool = True
    uvicorn_workers: int = 1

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
    gitlee_session_cookie_domain: str | None = None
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

    @field_validator(
        "database_url",
        "direct_database_url",
        "celery_broker_url",
        "celery_result_backend",
        "github_token",
        "gitlee_session_cookie_domain",
        "gitlee_ai_api_key",
        "gitlee_error_tracking_dsn",
        "gitlee_maintenance_token",
        mode="before",
    )
    @classmethod
    def _empty_string_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("gitlee_celery_worker_concurrency", "uvicorn_workers")
    @classmethod
    def _validate_positive_worker_count(cls, value: int) -> int:
        if value < 1:
            raise ValueError("Worker count and concurrency must be at least 1")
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

    def _raw_primary_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field
    @property
    def async_database_url(self) -> str:
        """Return the normalized SQLAlchemy asyncpg connection URL."""
        normalized, _ = normalize_asyncpg_database_url(self._raw_primary_database_url())
        return normalized

    @computed_field
    @property
    def async_database_connect_args(self) -> dict[str, Any]:
        """Return asyncpg connect_args including TLS and pooled-statement settings."""
        _, url_args = normalize_asyncpg_database_url(self._raw_primary_database_url())
        args: dict[str, Any] = {
            "timeout": self.db_connect_timeout_seconds,
            "command_timeout": max(30.0, self.db_connect_timeout_seconds * 3.0),
        }
        if "ssl" in url_args:
            args["ssl"] = url_args["ssl"]
        elif self.db_ssl_require:
            args["ssl"] = "require"

        if self.db_disable_prepared_statements is True:
            args["statement_cache_size"] = 0
        elif self.db_disable_prepared_statements is None and "statement_cache_size" in url_args:
            args["statement_cache_size"] = url_args["statement_cache_size"]
        return args

    @computed_field
    @property
    def alembic_database_url(self) -> str:
        """Return the Alembic migration URL (prefers DIRECT_DATABASE_URL over DATABASE_URL)."""
        raw = self.direct_database_url or self._raw_primary_database_url()
        normalized, _ = normalize_asyncpg_database_url(raw)
        return normalized

    @computed_field
    @property
    def alembic_database_connect_args(self) -> dict[str, Any]:
        """Return asyncpg connect_args for Alembic migrations."""
        raw = self.direct_database_url or self._raw_primary_database_url()
        _, url_args = normalize_asyncpg_database_url(raw)
        args: dict[str, Any] = {"timeout": max(15.0, self.db_connect_timeout_seconds)}
        if "ssl" in url_args:
            args["ssl"] = url_args["ssl"]
        elif self.db_ssl_require:
            args["ssl"] = "require"
        if self.db_disable_prepared_statements is True:
            args["statement_cache_size"] = 0
        elif self.db_disable_prepared_statements is None and "statement_cache_size" in url_args:
            args["statement_cache_size"] = url_args["statement_cache_size"]
        return args

    @computed_field
    @property
    def is_single_db_redis(self) -> bool:
        """Return True for Upstash or explicit single-DB Redis deployments."""
        if self.gitlee_redis_single_db is not None:
            return self.gitlee_redis_single_db
        return _is_upstash_redis_url(self.redis_url)

    @computed_field
    @property
    def resolved_celery_broker_url(self) -> str:
        """Return Celery broker URL (DB 0 on single-DB Upstash, DB 1 on local Redis)."""
        if self.celery_broker_url:
            return self.celery_broker_url
        if self.is_single_db_redis:
            return self._replace_redis_db(self.redis_url, 0)
        return self._replace_redis_db(self.redis_url, 1)

    @computed_field
    @property
    def resolved_celery_result_backend(self) -> str:
        """Return Celery result backend URL (DB 0 on single-DB Upstash, DB 2 on local Redis)."""
        if self.celery_result_backend:
            return self.celery_result_backend
        if self.is_single_db_redis:
            return self._replace_redis_db(self.redis_url, 0)
        return self._replace_redis_db(self.redis_url, 2)

    @staticmethod
    def _replace_redis_db(url: str, db_index: int) -> str:
        parsed = urlparse(url.strip())
        clean_path = f"/{db_index}"
        return urlunparse(parsed._replace(path=clean_path))


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()
