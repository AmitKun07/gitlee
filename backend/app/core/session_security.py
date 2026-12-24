import hashlib
import secrets
from urllib.parse import urlparse

from fastapi import HTTPException, Request, Response, status

from app.core.config import Settings

_UNSAFE_METHODS = frozenset({"POST", "PATCH", "PUT", "DELETE"})


def hash_session_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of an opaque raw session token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_session_token() -> tuple[str, str, str]:
    """Generate CSPRNG session token, SHA-256 hash, and non-sensitive masked label."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_session_token(raw_token)
    masked_id = f"sess_...{raw_token[-6:]}"
    return raw_token, token_hash, masked_id


def set_session_cookie(
    response: Response,
    *,
    raw_token: str,
    settings: Settings,
    max_age_seconds: int,
) -> None:
    """Attach the anonymous browser session HttpOnly cookie."""
    cookie_kwargs: dict[str, object] = {
        "key": settings.gitlee_session_cookie_name,
        "value": raw_token,
        "max_age": max_age_seconds,
        "httponly": True,
        "secure": settings.resolved_session_cookie_secure,
        "samesite": settings.gitlee_session_cookie_samesite,
        "path": "/",
    }
    if settings.gitlee_session_cookie_domain:
        cookie_kwargs["domain"] = settings.gitlee_session_cookie_domain
    response.set_cookie(**cookie_kwargs)  # type: ignore[arg-type]


def clear_session_cookie(response: Response, settings: Settings) -> None:
    """Expire and remove the anonymous browser session cookie."""
    delete_kwargs: dict[str, object] = {
        "key": settings.gitlee_session_cookie_name,
        "httponly": True,
        "secure": settings.resolved_session_cookie_secure,
        "samesite": settings.gitlee_session_cookie_samesite,
        "path": "/",
    }
    if settings.gitlee_session_cookie_domain:
        delete_kwargs["domain"] = settings.gitlee_session_cookie_domain
    response.delete_cookie(**delete_kwargs)  # type: ignore[arg-type]


def _extract_origin(url_value: str) -> str | None:
    parsed = urlparse(url_value.strip())
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    return None


def validate_csrf_origin(request: Request, settings: Settings) -> None:
    """Validate Sec-Fetch-Site and Origin/Referer on cookie state mutations."""
    if request.method.upper() not in _UNSAFE_METHODS:
        return

    has_cookie = settings.gitlee_session_cookie_name in request.cookies
    if not has_cookie:
        return

    sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_fetch_site == "cross-site":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-site state-changing request rejected by CSRF policy.",
        )

    raw_origin = request.headers.get("origin") or request.headers.get("referer")
    if not raw_origin:
        # Allow non-browser HTTP clients when Origin/Referer are absent
        return

    req_origin = _extract_origin(raw_origin)
    allowed = {o.strip().rstrip("/").lower() for o in settings.cors_origins if o != "*"}
    host = request.headers.get("host")
    if host:
        scheme = request.url.scheme or "http"
        if settings.gitlee_trusted_proxy_headers:
            raw_proto = request.headers.get("x-forwarded-proto") or ""
            fwd_proto = raw_proto.split(",", 1)[0].strip().lower()
            if fwd_proto in ("http", "https"):
                scheme = fwd_proto
        allowed.add(f"{scheme.lower()}://{host.lower()}")

    if req_origin is None or req_origin not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin state-changing request rejected by CSRF origin policy.",
        )
