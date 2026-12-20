import logging
from typing import Any

from app.core.config import Settings
from app.core.logging import sanitize_log_text

logger = logging.getLogger(__name__)

_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "password",
        "secret",
        "token",
        "api_key",
        "session",
        "gitlee_session",
        "x-gitlee-session",
        "messages",
        "ai_ready_context",
    }
)


def scrub_error_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Recursively strip secrets, cookies, tokens, and private prompt payloads."""
    cleaned: dict[str, Any] = {}
    for key, value in payload.items():
        lowered = key.lower()
        if any(marker in lowered for marker in _SENSITIVE_KEYS):
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[key] = scrub_error_payload(value)
        elif isinstance(value, str):
            cleaned[key] = sanitize_log_text(value)
        else:
            cleaned[key] = value
    return cleaned


def report_exception(
    *,
    exc: Exception,
    operation: str,
    request_id: str | None,
    settings: Settings,
    context: dict[str, Any] | None = None,
) -> bool:
    """Record sanitized error telemetry when optional error tracking DSN is configured."""
    safe_context = scrub_error_payload(context or {})
    dsn = settings.gitlee_error_tracking_dsn
    if dsn is None:
        return False

    # Placeholder non-blocking hook: avoids forcing mandatory external SDK dependencies while
    # guaranteeing scrubbed payloads if a downstream transport/webhook is wired by operators.
    logger.error(
        "Error tracking event captured (operation=%s, error=%s, request_id=%s, context=%s)",
        operation,
        type(exc).__name__,
        request_id or "-",
        safe_context,
    )
    return True
