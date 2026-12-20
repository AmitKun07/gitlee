import json
import logging
import re
import sys
from datetime import UTC, datetime

from app.core.correlation import get_operation, get_request_id

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(gitlee_session=)([^;\s]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(X-Gitlee-Session[:=]\s*)([^\s,;]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(Authorization[:=]\s*Bearer\s+)([^\s,;]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(Bearer\s+)([A-Za-z0-9._\-]{8,})", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\b(ghp_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,})\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\b(sk-[A-Za-z0-9\-_]{12,})\b"), "[REDACTED_API_KEY]"),
    (
        re.compile(r"((?:postgresql(?:\+asyncpg)?|rediss?|https?)://[^:\s/]*:)([^@\s/]+)(@)"),
        r"\1[REDACTED]\3",
    ),
)


def sanitize_log_text(message: str) -> str:
    """Redact common tokens, cookies, passwords, and DSN secrets from log lines."""
    redacted = message
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


class _RedactingContextFilter(logging.Filter):
    """Attach correlation metadata and redact sensitive values on every LogRecord."""

    def __init__(self, *, service: str, environment: str) -> None:
        super().__init__()
        self._service = service
        self._environment = environment

    def filter(self, record: logging.LogRecord) -> bool:
        record.service = self._service
        record.environment = self._environment
        record.request_id = getattr(record, "request_id", None) or get_request_id() or "-"
        record.operation = getattr(record, "operation", None) or get_operation() or "-"
        rendered = sanitize_log_text(record.getMessage())
        record.msg = rendered
        record.args = ()
        return True


class _JsonLogFormatter(logging.Formatter):
    """Emit structured single-line JSON logs for production aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "service": getattr(record, "service", "gitlee-api"),
            "environment": getattr(record, "environment", "development"),
            "request_id": getattr(record, "request_id", "-"),
            "operation": getattr(record, "operation", "-"),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for optional_field in ("duration_ms", "outcome", "error_category", "status_code"):
            val = getattr(record, optional_field, None)
            if val is not None:
                payload[optional_field] = val
        return json.dumps(payload, default=str)


def configure_logging(
    level: str = "INFO",
    *,
    service: str = "gitlee-api",
    environment: str = "development",
    log_format: str = "auto",
) -> None:
    """Configure structured JSON or console standard-output logging safely."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    use_json = log_format == "json" or (
        log_format == "auto" and environment in {"production", "staging"}
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(_RedactingContextFilter(service=service, environment=environment))
    if use_json:
        handler.setFormatter(_JsonLogFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                fmt=(
                    "%(asctime)s | %(levelname)-8s | %(service)s | "
                    "req=%(request_id)s | %(name)s | %(message)s"
                ),
                datefmt="%Y-%m-%dT%H:%M:%S",
            )
        )

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(numeric_level)
    root_logger.addHandler(handler)
