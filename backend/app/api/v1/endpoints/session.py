from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import extract_raw_session_token, get_current_session, get_session_service
from app.core.config import get_settings
from app.core.rate_limit import check_rate_limit, get_client_ip_hash, raise_rate_limit_exceeded
from app.core.session_security import (
    clear_session_cookie,
    set_session_cookie,
    validate_csrf_origin,
)
from app.db.session import get_db_session
from app.models.session import AnonymousSession
from app.schemas.session import (
    SessionPreferencesUpdateRequest,
    SessionRevokeResponse,
    SessionStatusResponse,
)
from app.services.session import SessionService

router = APIRouter(prefix="/session", tags=["session"])


@router.get(
    "",
    response_model=SessionStatusResponse,
    summary="Inspect current anonymous browser session status and limits",
)
async def get_session_status(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
    service: SessionService = Depends(get_session_service),
) -> SessionStatusResponse:
    """Return active session status without exposing raw tokens."""
    settings = get_settings()
    raw_token = extract_raw_session_token(request, settings)
    status_resp = await service.get_status(raw_token)
    await db.commit()
    return status_resp


@router.post(
    "",
    response_model=SessionStatusResponse,
    summary="Initialize or reuse an anonymous browser session",
)
async def initialize_or_reuse_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
    service: SessionService = Depends(get_session_service),
) -> SessionStatusResponse:
    """Reuse an active session cookie or issue a fresh HttpOnly anonymous session cookie."""
    settings = get_settings()
    validate_csrf_origin(request, settings)
    raw_token = extract_raw_session_token(request, settings)
    if not raw_token:
        rate_result = await check_rate_limit(
            scope="session_create",
            identifier=get_client_ip_hash(request, settings),
            limit=settings.gitlee_session_create_rate_limit_per_minute,
            enabled=settings.gitlee_api_rate_limit_enabled,
        )
        if not rate_result.allowed:
            raise_rate_limit_exceeded(
                rate_result,
                "Too many session initializations from this client. Please retry shortly.",
            )
    row, new_raw, created = await service.ensure_or_create(raw_token)
    await db.commit()
    await db.refresh(row)

    if new_raw is not None:
        max_age = max(60, int((row.expires_at - datetime.now(UTC)).total_seconds()))
        set_session_cookie(
            response,
            raw_token=new_raw,
            settings=settings,
            max_age_seconds=max_age,
        )
    if created:
        response.status_code = status.HTTP_201_CREATED
    return service.to_status_response(row)


@router.post(
    "/refresh",
    response_model=SessionStatusResponse,
    summary="Extend active anonymous session expiration within max lifetime",
)
async def refresh_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
    service: SessionService = Depends(get_session_service),
) -> SessionStatusResponse:
    """Extend session expiry and refresh HttpOnly cookie max-age."""
    settings = get_settings()
    validate_csrf_origin(request, settings)
    raw_token = extract_raw_session_token(request, settings)
    refreshed = await service.refresh_session(raw_token)
    if refreshed is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No active anonymous browser session to refresh.",
        )
    await db.commit()
    await db.refresh(refreshed)
    if raw_token:
        max_age = max(60, int((refreshed.expires_at - datetime.now(UTC)).total_seconds()))
        set_session_cookie(
            response,
            raw_token=raw_token,
            settings=settings,
            max_age_seconds=max_age,
        )
    return service.to_status_response(refreshed)


@router.patch(
    "/preferences",
    response_model=SessionStatusResponse,
    summary="Update workspace preferences for the active session",
)
async def update_session_preferences(
    payload: SessionPreferencesUpdateRequest,
    current_session: AnonymousSession = Depends(get_current_session),
    db: AsyncSession = Depends(get_db_session),
    service: SessionService = Depends(get_session_service),
) -> SessionStatusResponse:
    """Update non-sensitive UI preferences bound to the active session."""
    updated = await service.update_preferences(current_session, payload)
    await db.commit()
    return updated


@router.delete(
    "",
    response_model=SessionRevokeResponse,
    summary="Revoke current anonymous session and clear cookie + Redis namespace",
)
async def revoke_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
    service: SessionService = Depends(get_session_service),
) -> SessionRevokeResponse:
    """Revoke the active session, clear its HttpOnly cookie, and flush its Redis cache keys."""
    settings = get_settings()
    validate_csrf_origin(request, settings)
    raw_token = extract_raw_session_token(request, settings)
    result = await service.revoke_session(raw_token)
    await db.commit()
    clear_session_cookie(response, settings)
    return result
