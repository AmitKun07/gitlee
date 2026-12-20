from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.intelligence import IntelligenceService
from app.intelligence.schemas import DevelopmentProfileResponse, IntelligenceReportResponse
from app.models.session import AnonymousSession
from app.repositories.analytics import AnalyticsRepository
from app.schemas.profile import SLUG_PATTERN

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


def get_intelligence_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> IntelligenceService:
    """Provide session-scoped IntelligenceService wired with repository and Redis cache."""
    return IntelligenceService(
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
    "/{slug}/insights",
    response_model=IntelligenceReportResponse,
    summary="Retrieve explainable developer intelligence insights and period trends",
)
async def get_intelligence_insights(
    slug: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> IntelligenceReportResponse:
    """Return prioritized rule-based insights, traceable evidence, and trend comparisons."""
    clean_slug = _validate_slug(slug)
    try:
        result = await service.get_insights(clean_slug, from_date=from_date, to_date=to_date)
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
    "/{slug}/development-profile",
    response_model=DevelopmentProfileResponse,
    summary="Retrieve multi-dimensional developer intelligence profile",
)
async def get_development_profile(
    slug: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> DevelopmentProfileResponse:
    """Return separate transparent activity dimensions, strengths, and recommendations."""
    clean_slug = _validate_slug(slug)
    try:
        result = await service.get_development_profile(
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
