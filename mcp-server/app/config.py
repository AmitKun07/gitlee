from functools import lru_cache
from urllib.parse import urlparse

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class MCPSettings(BaseSettings):
    """Configuration for the standalone Gitlee MCP server."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    gitlee_api_base_url: str = "http://localhost:8000"
    gitlee_api_timeout_seconds: float = 10.0
    gitlee_mcp_log_level: str = "INFO"
    gitlee_session_token: str | None = None

    @field_validator("gitlee_api_base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(
                "GITLEE_API_BASE_URL must be a valid http:// or https:// URL with a host"
            )
        return cleaned

    @field_validator("gitlee_api_timeout_seconds")
    @classmethod
    def _validate_timeout(cls, value: float) -> float:
        if value <= 0 or value > 120:
            raise ValueError("GITLEE_API_TIMEOUT_SECONDS must be between 0 and 120 seconds")
        return value


@lru_cache
def get_mcp_settings() -> MCPSettings:
    """Return cached MCP server settings."""
    return MCPSettings()
