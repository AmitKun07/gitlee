import json
import os
import ssl
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import Field, SecretStr, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

EnvironmentMode = Literal["development", "production", "test"]
ALLOWED_ENV_MODES: tuple[EnvironmentMode, ...] = ("development", "production", "test")

_ENV_FILENAME_MAP: dict[EnvironmentMode, str] = {
    "development": ".env",
    "production": ".env.production",
    "test": ".env.test",
}

_LOCALHOST_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})


@dataclass(frozen=True, slots=True)
class EnvironmentSelection:
    """Resolved runtime mode and single dotenv file path before Settings instantiation."""

    mode: EnvironmentMode
    env_file: Path | None
    explicit_file: bool
    source_label: str


def _parse_gitlee_env(raw_mode: str | None) -> EnvironmentMode:
    if raw_mode is None or not raw_mode.strip():
        return "development"
    cleaned = raw_mode.strip().lower()
    if cleaned not in ALLOWED_ENV_MODES:
        allowed = ", ".join(ALLOWED_ENV_MODES)
        raise ValueError(f"Unsupported GITLEE_ENV '{raw_mode}'. Expected one of: {allowed}.")
    return cleaned  # type: ignore[return-value]


def _resolve_explicit_env_file(raw_path: str) -> Path:
    candidate = Path(raw_path.strip())
    if not candidate.is_absolute():
        backend_rel = BACKEND_DIR / candidate
        candidate = backend_rel if backend_rel.is_file() else (REPO_ROOT / candidate)
    if not candidate.is_file():
        raise FileNotFoundError(
            f"Explicit environment file specified by GITLEE_ENV_FILE does not exist: {raw_path}"
        )
    return candidate


def resolve_environment_selection(
    *,
    gitlee_env: str | None = None,
    gitlee_env_file: str | None = None,
    backend_dir: Path | None = None,
    repo_root: Path | None = None,
) -> EnvironmentSelection:
    """Select the single active dotenv file strictly according to GITLEE_ENV / GITLEE_ENV_FILE."""
    mode = _parse_gitlee_env(
        gitlee_env if gitlee_env is not None else os.environ.get("GITLEE_ENV")
    )
    explicit_raw = (
        gitlee_env_file if gitlee_env_file is not None else os.environ.get("GITLEE_ENV_FILE")
    )
    resolved_backend = backend_dir or BACKEND_DIR
    resolved_root = repo_root or resolved_backend.parent

    if explicit_raw is not None and explicit_raw.strip():
        path = _resolve_explicit_env_file(explicit_raw)
        return EnvironmentSelection(
            mode=mode,
            env_file=path,
            explicit_file=True,
            source_label=str(path),
        )

    filename = _ENV_FILENAME_MAP[mode]
    candidates = [resolved_backend / filename, resolved_root / filename]
    selected = next((candidate for candidate in candidates if candidate.is_file()), None)

    if selected is None:
        if mode == "production":
            has_os_prod_urls = bool(
                (os.environ.get("DATABASE_URL") or "").strip()
                and (os.environ.get("REDIS_URL") or "").strip()
            )
            if not has_os_prod_urls:
                expected_list = " or ".join(str(p) for p in candidates)
                raise FileNotFoundError(
                    f"GITLEE_ENV=production requires an environment file ({expected_list}) "
                    "or explicit DATABASE_URL + REDIS_URL OS environment variables."
                )
        return EnvironmentSelection(
            mode=mode,
            env_file=None,
            explicit_file=False,
            source_label="OS environment only (no dotenv file loaded)",
        )

    return EnvironmentSelection(
        mode=mode,
        env_file=selected,
        explicit_file=False,
        source_label=str(selected),
    )


def _is_localhost_hostname(hostname: str | None) -> bool:
    if not hostname:
        return True
    low = hostname.strip().lower()
    return low in _LOCALHOST_HOSTS or low.endswith(".localhost")


def _is_managed_cloud_url(raw_url: str | None) -> tuple[bool, str | None]:
    if not raw_url:
        return False, None
    parsed = urlparse(raw_url.strip())
    host = (parsed.hostname or "").lower()
    if host.endswith(".neon.tech") or host == "neon.tech":
        return True, "neon"
    if host.endswith(".upstash.io") or host == "upstash.io":
        return True, "upstash"
    return False, None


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


def normalize_redis_url(raw_url: str) -> str:
    """Ensure managed Upstash Redis URLs always use TLS (rediss://)."""
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)
    hostname = (parsed.hostname or "").lower()
    if (
        (hostname == "upstash.io" or hostname.endswith(".upstash.io"))
        and parsed.scheme.lower() == "redis"
    ):
        cleaned = urlunparse(parsed._replace(scheme="rediss"))
    return cleaned


_TEMPLATE_HOST_MARKERS: tuple[str, ...] = (
    "ep-example-",
    ".region.aws.neon.tech",
    "subdomain.upstash.io",
    "neon_pooler_host",
    "neon_direct_host",
    "upstash_host",
)


_TEMPLATE_TOKEN_MARKERS: tuple[str, ...] = (
    "replace_with",
    "replace-with",
    "your_github",
    "your-github",
    "your_token",
    "your-token",
    "example_token",
    "placeholder",
    "changeme",
)


def sanitize_github_token(raw_token: object) -> str | None:
    """Normalize empty or template placeholder GitHub tokens to None."""
    if raw_token is None or not isinstance(raw_token, str):
        return None
    cleaned = raw_token.strip()
    if not cleaned:
        return None
    lowered = cleaned.lower()
    if (lowered.startswith("<") and lowered.endswith(">")) or any(
        marker in lowered for marker in _TEMPLATE_TOKEN_MARKERS
    ):
        return None
    return cleaned


def _has_template_placeholder_host(raw_url: str | None) -> str | None:
    if not raw_url:
        return None
    host = (urlparse(raw_url.strip()).hostname or "").lower()
    for marker in _TEMPLATE_HOST_MARKERS:
        if marker in host:
            return host
    return None


def normalize_cors_origin(origin: str) -> str:
    """Normalize an allowed CORS origin to exact browser Origin format (no trailing slash)."""
    cleaned = origin.strip().strip("\"'").rstrip("/")
    if not cleaned or cleaned == "*":
        return cleaned
    parsed = urlparse(cleaned)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    return cleaned


def parse_cors_origins(value: object) -> list[str]:
    """Parse JSON list or comma-separated CORS origins and deduplicate cleanly."""
    raw_items: list[str] = []
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                decoded = json.loads(text)
            except json.JSONDecodeError:
                decoded = [part for part in text.split(",")]
            if isinstance(decoded, list):
                raw_items = [str(item) for item in decoded]
            else:
                raw_items = [str(decoded)]
        else:
            raw_items = [part for part in text.split(",")]
    elif isinstance(value, (list, tuple, set)):
        raw_items = [str(item) for item in value]
    else:
        raw_items = [str(value)]

    normalized: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        norm = normalize_cors_origin(item)
        if norm and norm not in seen:
            seen.add(norm)
            normalized.append(norm)
    return normalized


class Settings(BaseSettings):
    """Application configuration loaded cleanly for development, production, or test."""

    model_config = SettingsConfigDict(
        env_file=None,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    def __init__(self, **values: Any) -> None:
        if "_env_file" in values:
            raw_gitlee_env = values.get("gitlee_env") or os.environ.get("GITLEE_ENV")
            mode = _parse_gitlee_env(raw_gitlee_env)
            explicit_file = values["_env_file"]
            selection = EnvironmentSelection(
                mode=mode,
                env_file=Path(explicit_file) if explicit_file else None,
                explicit_file=bool(explicit_file),
                source_label=str(explicit_file) if explicit_file else "explicit _env_file=None",
            )
            values.setdefault("gitlee_env", mode)
            super().__init__(**values)
        else:
            selection = resolve_environment_selection(
                gitlee_env=values.get("gitlee_env"),
                gitlee_env_file=os.environ.get("GITLEE_ENV_FILE"),
            )
            values.setdefault("gitlee_env", selection.mode)
            super().__init__(_env_file=selection.env_file, **values)
        self._env_selection = selection

    app_name: str = "Gitlee API"
    app_version: str = "1.0.0"
    gitlee_env: EnvironmentMode = "development"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    log_format: Literal["auto", "console", "json"] = "auto"

    api_v1_prefix: str = "/api/v1"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: Annotated[list[str], NoDecode] = Field(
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
    gitlee_allow_production_migration: bool = False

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

    @property
    def selected_env_file(self) -> Path | None:
        """Return the dotenv file path used to construct this Settings instance, if any."""
        sel = getattr(self, "_env_selection", None)
        return sel.env_file if sel is not None else None

    @property
    def selected_env_source(self) -> str:
        """Human-readable label describing which dotenv file or OS source populated Settings."""
        sel = getattr(self, "_env_selection", None)
        return sel.source_label if sel is not None else "OS environment"

    @computed_field
    @property
    def resolved_session_cookie_secure(self) -> bool:
        """Use Secure cookie automatically in production unless explicitly overridden."""
        if self.gitlee_session_cookie_secure is not None:
            return self.gitlee_session_cookie_secure
        return self.environment == "production"

    @field_validator("gitlee_env", mode="before")
    @classmethod
    def _validate_gitlee_env_mode(cls, value: object) -> EnvironmentMode:
        if value is None:
            return "development"
        return _parse_gitlee_env(str(value))

    @field_validator(
        "database_url",
        "direct_database_url",
        "celery_broker_url",
        "celery_result_backend",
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

    @field_validator("github_token", mode="before")
    @classmethod
    def _sanitize_github_token_field(cls, value: object) -> str | None:
        return sanitize_github_token(value)

    @field_validator("redis_url", mode="before")
    @classmethod
    def _normalize_upstash_redis_tls(cls, value: object) -> object:
        if isinstance(value, str) and value.strip():
            return normalize_redis_url(value)
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _normalize_cors_origins_list(cls, value: object) -> list[str]:
        return parse_cors_origins(value)

    @field_validator("gitlee_celery_worker_concurrency", "uvicorn_workers")
    @classmethod
    def _validate_positive_worker_count(cls, value: int) -> int:
        if value < 1:
            raise ValueError("Worker count and concurrency must be at least 1")
        return value

    @field_validator("api_port")
    @classmethod
    def _validate_api_port_range(cls, value: int) -> int:
        if value < 1 or value > 65535:
            raise ValueError("api_port must be between 1 and 65535")
        return value

    @model_validator(mode="after")
    def _validate_security_invariants(self) -> "Settings":
        # Align environment with GITLEE_ENV when ENVIRONMENT wasn't explicitly specified
        if "environment" not in self.model_fields_set and self.gitlee_env != self.environment:
            self.environment = self.gitlee_env

        if self.gitlee_session_ttl_hours > self.gitlee_session_max_lifetime_days * 24:
            raise ValueError(
                "gitlee_session_ttl_hours must not exceed gitlee_session_max_lifetime_days * 24"
            )
        if (
            self.gitlee_session_cookie_samesite == "none"
            and not self.resolved_session_cookie_secure
        ):
            raise ValueError("SameSite=none session cookies require Secure=true")

        is_prod = self.gitlee_env == "production" or self.environment == "production"
        if is_prod:
            if any(origin.strip() == "*" for origin in self.cors_origins):
                raise ValueError("Wildcard CORS origins ('*') are forbidden in production")
            if self.debug:
                raise ValueError("DEBUG=true is forbidden in production")
            if not self.database_url:
                raise ValueError(
                    "Production mode requires DATABASE_URL "
                    "(localhost PostgreSQL fallback is forbidden)."
                )
            db_host = urlparse(self.async_database_url).hostname
            if _is_localhost_hostname(db_host):
                raise ValueError(
                    "Production DATABASE_URL must target managed PostgreSQL, never localhost."
                )
            if bad_db := _has_template_placeholder_host(self.async_database_url):
                raise ValueError(
                    f"Production DATABASE_URL still uses placeholder host '{bad_db}'. "
                    "Replace it with your real Neon endpoint and clear stale OS env vars."
                )
            if bad_direct := _has_template_placeholder_host(self.alembic_database_url):
                raise ValueError(
                    f"Production DIRECT_DATABASE_URL still uses placeholder host '{bad_direct}'. "
                    "Replace it with your real Neon endpoint and clear stale OS env vars."
                )
            if "redis_url" not in self.model_fields_set and not os.environ.get("REDIS_URL"):
                raise ValueError(
                    "Production mode requires REDIS_URL (localhost Redis fallback is forbidden)."
                )
            redis_host = urlparse(self.redis_url.strip()).hostname
            if _is_localhost_hostname(redis_host):
                raise ValueError(
                    "Production REDIS_URL must target managed Redis (e.g. Upstash), "
                    "never localhost."
                )
            if bad_redis := _has_template_placeholder_host(self.redis_url):
                raise ValueError(
                    f"Production REDIS_URL still uses placeholder host '{bad_redis}'. "
                    "Replace it with your real Upstash endpoint and clear stale OS env vars."
                )

        if self.gitlee_env == "test" or self.environment == "test":
            for label, raw_url in (
                ("DATABASE_URL", self.database_url),
                ("DIRECT_DATABASE_URL", self.direct_database_url),
                ("REDIS_URL", self.redis_url),
            ):
                is_cloud, provider = _is_managed_cloud_url(raw_url)
                if is_cloud:
                    raise ValueError(
                        f"Test mode must never connect {label} "
                        f"to managed {provider} infrastructure."
                    )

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
