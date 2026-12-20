import re
from contextvars import ContextVar, Token
from uuid import uuid4

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{4,64}$")
_request_id_var: ContextVar[str | None] = ContextVar("gitlee_request_id", default=None)
_operation_var: ContextVar[str | None] = ContextVar("gitlee_operation", default=None)


def normalize_request_id(candidate: str | None) -> str:
    """Validate an incoming correlation/request ID or generate a fresh UUID hex string."""
    if candidate:
        cleaned = candidate.strip()
        if _REQUEST_ID_PATTERN.match(cleaned):
            return cleaned
    return uuid4().hex


def get_request_id() -> str | None:
    """Return the active request correlation ID from contextvars."""
    return _request_id_var.get()


def set_request_id(request_id: str | None) -> Token[str | None]:
    """Bind a request correlation ID into the current execution context."""
    return _request_id_var.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the previous request correlation ID token."""
    _request_id_var.reset(token)


def get_operation() -> str | None:
    """Return the active logical operation label from contextvars."""
    return _operation_var.get()


def set_operation(operation: str | None) -> Token[str | None]:
    """Bind a logical operation name into the current execution context."""
    return _operation_var.set(operation)


def reset_operation(token: Token[str | None]) -> None:
    """Restore the previous operation label token."""
    _operation_var.reset(token)
