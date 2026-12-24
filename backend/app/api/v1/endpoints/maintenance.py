import hmac
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.rate_limit import check_rate_limit, get_client_ip_hash, raise_rate_limit_exceeded
from app.db.session import get_db_session
from app.services.maintenance import (
    run_cleanup_expired_sessions,
    run_enqueue_tracked_syncs,
    run_refresh_periodic_analytics,
)

router = APIRouter(prefix="/internal/maintenance", tags=["maintenance"])


async def require_maintenance_auth(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Authenticate internal scheduled automation callers with constant-time token check."""
    configured = settings.gitlee_maintenance_token
    if configured is None or not configured.get_secret_value().strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internal maintenance endpoints disabled (GITLEE_MAINTENANCE_TOKEN unset).",
        )

    rate = await check_rate_limit(
        scope="maintenance",
        identifier=get_client_ip_hash(request, settings),
        limit=30,
        enabled=settings.gitlee_api_rate_limit_enabled,
    )
    if not rate.allowed:
        raise_rate_limit_exceeded(rate, "Maintenance endpoint rate limit exceeded.")

    supplied = request.headers.get("x-gitlee-maintenance-token", "").strip()
    if not supplied:
        auth_header = request.headers.get("authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            supplied = auth_header[7:].strip()

    expected = configured.get_secret_value().strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing maintenance authorization token.",
        )


@router.post(
    "/cleanup-sessions",
    dependencies=[Depends(require_maintenance_auth)],
    summary="Purge expired and revoked anonymous browser sessions",
)
async def cleanup_sessions_endpoint(
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await run_cleanup_expired_sessions(session)


@router.post(
    "/sync-tracked",
    dependencies=[Depends(require_maintenance_auth)],
    summary="Enqueue idempotent periodic provider syncs for active linked profiles",
)
async def sync_tracked_endpoint(
    provider: Literal["all", "github", "leetcode"] = Query(default="all"),
    limit: int = Query(default=20, ge=1, le=50),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await run_enqueue_tracked_syncs(session, provider=provider, limit=limit)


@router.post(
    "/refresh-analytics",
    dependencies=[Depends(require_maintenance_auth)],
    summary="Rebuild daily activity calendars and warm analytics caches",
)
async def refresh_analytics_endpoint(
    limit: int = Query(default=20, ge=1, le=50),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await run_refresh_periodic_analytics(session, limit=limit)
