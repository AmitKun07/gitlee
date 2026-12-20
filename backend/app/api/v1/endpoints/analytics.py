from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.models.session import AnonymousSession
from app.repositories.analytics import AnalyticsRepository
from app.schemas.analytics import (
    AnalyticsConsistencyResponse,
    AnalyticsGitHubResponse,
    AnalyticsLeetCodeResponse,
    AnalyticsOverviewResponse,
    AnalyticsTrendsResponse,
)
from app.schemas.profile import SLUG_PATTERN
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])


def get_analytics_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> AnalyticsService:
    """Provide session-scoped AnalyticsService wired with repository and Redis cache."""
    return AnalyticsService(
        repository=AnalyticsRepository(session, session_scope_id=current_session.id),
        cache=CacheStore(),
    )


def _validate_slug(slug: str) -> str:
    cleaned = slug.strip().lower()
    if not cleaned or not SLUG_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Developer slug must contain lowercase alphanumeric characters and hyphens only",
        )
    return cleaned


@router.get(
    "/{slug}/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Retrieve advanced analytics overview for a developer",
)
async def get_analytics_overview(
    slug: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsOverviewResponse:
    """Return unified analytics metrics, consistency, data availability, and provider details."""
    clean_slug = _validate_slug(slug)
    try:
        result = await service.get_overview(clean_slug, from_date=from_date, to_date=to_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{clean_slug}' not found",
        )
    return result


@router.get(
    "/{slug}/trends",
    response_model=AnalyticsTrendsResponse,
    summary="Retrieve chronological daily, weekly, monthly, and weekday activity trends",
)
async def get_analytics_trends(
    slug: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsTrendsResponse:
    """Return time-bucketed activity distributions in the developer's configured timezone."""
    clean_slug = _validate_slug(slug)
    try:
        result = await service.get_trends(clean_slug, from_date=from_date, to_date=to_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{clean_slug}' not found",
        )
    return result


@router.get(
    "/{slug}/consistency",
    response_model=AnalyticsConsistencyResponse,
    summary="Retrieve coverage-scoped consistency ratios, streaks, and inactivity gaps",
)
async def get_analytics_consistency(
    slug: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsConsistencyResponse:
    """Return active ratios, week/month consistency, consecutive weeks, and known gaps."""
    clean_slug = _validate_slug(slug)
    try:
        result = await service.get_consistency(clean_slug, from_date=from_date, to_date=to_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{clean_slug}' not found",
        )
    return result


@router.get(
    "/{slug}/github",
    response_model=AnalyticsGitHubResponse,
    summary="Retrieve GitHub contribution and public repository event analytics",
)
async def get_analytics_github(
    slug: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsGitHubResponse:
    """Return GitHub calendar contributions separately from recent public repository events."""
    clean_slug = _validate_slug(slug)
    try:
        result = await service.get_github_analytics(
            clean_slug, from_date=from_date, to_date=to_date
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{clean_slug}' not found",
        )
    return result


@router.get(
    "/{slug}/leetcode",
    response_model=AnalyticsLeetCodeResponse,
    summary="Retrieve LeetCode difficulty and recorded submission analytics",
)
async def get_analytics_leetcode(
    slug: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsLeetCodeResponse:
    """Return solved problem breakdown and bounded recent submission analytics."""
    clean_slug = _validate_slug(slug)
    try:
        result = await service.get_leetcode_analytics(
            clean_slug, from_date=from_date, to_date=to_date
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{clean_slug}' not found",
        )
    return result
