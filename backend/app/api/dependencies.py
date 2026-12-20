from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.store import CacheStore
from app.core.config import Settings, get_settings
from app.core.rate_limit import check_rate_limit, raise_rate_limit_exceeded
from app.core.session_security import validate_csrf_origin
from app.db.session import get_db_session
from app.models.session import AnonymousSession
from app.repositories.session import AnonymousSessionRepository
from app.services.session import SessionService


def extract_raw_session_token(request: Request, settings: Settings) -> str | None:
    """Resolve opaque session token from HttpOnly cookie or explicit MCP header."""
    cookie_token = request.cookies.get(settings.gitlee_session_cookie_name)
    if cookie_token and cookie_token.strip():
        return cookie_token.strip()
    header_token = request.headers.get("X-Gitlee-Session")
    if header_token and header_token.strip():
        return header_token.strip()
    return None


def get_session_service(
    session: AsyncSession = Depends(get_db_session),
) -> SessionService:
    """Provide SessionService wired with PostgreSQL repository and Redis cache."""
    return SessionService(
        repository=AnonymousSessionRepository(session),
        cache=CacheStore(),
        settings=get_settings(),
    )


async def get_current_session(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
    service: SessionService = Depends(get_session_service),
) -> AnonymousSession:
    """Enforce CSRF origin policy and authenticate an active non-expired anonymous session."""
    settings = get_settings()
    validate_csrf_origin(request, settings)
    raw_token = extract_raw_session_token(request, settings)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Anonymous browser session cookie is missing. "
                "Initialize via POST /api/v1/session."
            ),
        )

    active_session = await service.validate_token(raw_token)
    if active_session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Anonymous browser session is invalid, expired, or revoked.",
        )

    rate_result = await check_rate_limit(
        scope="session_api",
        identifier=str(active_session.id),
        limit=settings.gitlee_api_rate_limit_requests_per_minute,
        enabled=settings.gitlee_api_rate_limit_enabled,
    )
    if not rate_result.allowed:
        raise_rate_limit_exceeded(
            rate_result,
            "Session API rate limit exceeded. Please wait before retrying.",
        )

    # Persist throttled last_seen_at updates without interfering with route transactions
    await db.flush()
    return active_session
