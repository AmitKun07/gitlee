import logging
import sys


def configure_stderr_logging(level: str = "INFO") -> None:
    """Configure logging strictly to stderr so stdio MCP JSON-RPC remains clean."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stderr,
        force=True,
    )
