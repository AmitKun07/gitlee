import logging
import re
import sys

_MCP_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(X-Gitlee-Session[:=]\s*)([^\s,;]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(gitlee_session=)([^;\s]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(Bearer\s+)([^\s,;]+)", re.IGNORECASE), r"\1[REDACTED]"),
)


class _SecretScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for pat, repl in _MCP_SECRET_PATTERNS:
            msg = pat.sub(repl, msg)
        record.msg = msg
        record.args = ()
        return True


def configure_stderr_logging(level: str = "INFO") -> None:
    """Configure sanitized logging strictly to stderr so stdio MCP JSON-RPC remains clean."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stderr)
    handler.addFilter(_SecretScrubFilter())
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | gitlee-mcp | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(numeric_level)
    root_logger.addHandler(handler)
