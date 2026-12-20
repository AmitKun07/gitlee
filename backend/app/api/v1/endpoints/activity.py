from datetime import date

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.models.session import AnonymousSession
from app.repositories.activity import (
    DailyActivityRepository,
    GitHubActivityRepository,
    GitHubEventRepository,
    LeetCodeSubmissionRepository,
)
from app.repositories.profile import ProfileRepository
from app.schemas.activity import (
    ActivityDateRange,
    ActivityRebuildRequest,
    ActivityRebuildResponse,
    ActivityStreaksResponse,
    ActivitySummaryResponse,
    UnifiedCalendarResponse,
)
from app.schemas.profile import SLUG_PATTERN
from app.services.activity import ActivityService
from app.tasks.jobs.sync import rebuild_developer_activity_task

router = APIRouter(prefix="/activity", tags=["activity"])


def get_activity_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> ActivityService:
    """Provide session-scoped ActivityService wired with repositories and Redis cache."""
    return ActivityService(
        profile_repo=ProfileRepository(session, session_scope_id=current_session.id),
        github_activity_repo=GitHubActivityRepository(session),
        leetcode_submission_repo=LeetCodeSubmissionRepository(session),
        daily_activity_repo=DailyActivityRepository(session),
        github_event_repo=GitHubEventRepository(session),
        cache=CacheStore(),
    )


def _validate_developer_slug(username: str) -> str:
    cleaned = username.strip().lower()
    if not cleaned or not SLUG_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Developer slug must contain lowercase alphanumeric characters and hyphens only",
        )
    return cleaned


def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date",
        )


@router.get(
    "/{username}/calendar",
    response_model=UnifiedCalendarResponse,
    summary="Retrieve unified developer contribution calendar",
)
async def get_activity_calendar(
    username: str,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    service: ActivityService = Depends(get_activity_service),
) -> UnifiedCalendarResponse:
    """Return timezone-aware unified GitHub and LeetCode daily activity calendar."""
    slug = _validate_developer_slug(username)
    _validate_date_range(start_date, end_date)
    calendar = await service.get_activity_calendar(
        slug, start_date=start_date, end_date=end_date
    )
    if calendar is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{slug}' not found",
        )
    return calendar


@router.get(
    "/{username}/summary",
    response_model=ActivitySummaryResponse,
    summary="Retrieve unified developer activity summary and streaks",
)
async def get_activity_summary(
    username: str,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    service: ActivityService = Depends(get_activity_service),
) -> ActivitySummaryResponse:
    """Return aggregated activity metrics, streaks, and coverage metadata."""
    slug = _validate_developer_slug(username)
    _validate_date_range(start_date, end_date)
    summary = await service.get_activity_summary(
        slug, start_date=start_date, end_date=end_date
    )
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{slug}' not found",
        )
    return summary


@router.get(
    "/{username}/streaks",
    response_model=ActivityStreaksResponse,
    summary="Retrieve developer local-timezone activity streaks",
)
async def get_activity_streaks(
    username: str,
    service: ActivityService = Depends(get_activity_service),
) -> ActivityStreaksResponse:
    """Return current and longest streaks computed in the developer's configured timezone."""
    slug = _validate_developer_slug(username)
    streaks = await service.get_activity_streaks(slug)
    if streaks is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{slug}' not found",
        )
    return streaks


@router.post(
    "/{username}/rebuild",
    response_model=ActivityRebuildResponse,
    summary="Rebuild unified daily activity records for a developer",
)
async def rebuild_activity(
    username: str,
    response: Response,
    payload: ActivityRebuildRequest = Body(default_factory=ActivityRebuildRequest),
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
    service: ActivityService = Depends(get_activity_service),
) -> ActivityRebuildResponse:
    """Rebuild persisted DailyActivity rows synchronously or enqueue an async Celery task."""
    slug = _validate_developer_slug(username)
    if payload.async_execution:
        identity = await service.get_developer_identity(slug)
        if identity is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Developer profile '{slug}' not found",
            )
        task = rebuild_developer_activity_task.delay(
            developer_slug=identity.slug,
            start_date_iso=payload.start_date.isoformat() if payload.start_date else None,
            end_date_iso=payload.end_date.isoformat() if payload.end_date else None,
            session_scope_id=str(current_session.id),
        )
        response.status_code = status.HTTP_202_ACCEPTED
        return ActivityRebuildResponse(
            developer_slug=identity.slug,
            status="queued",
            timezone=identity.timezone,
            range=ActivityDateRange(
                start_date=payload.start_date, end_date=payload.end_date
            ),
            days_updated=0,
            task_id=str(task.id) if getattr(task, "id", None) else None,
        )

    rebuilt = await service.rebuild_developer_activity(
        slug, start_date=payload.start_date, end_date=payload.end_date
    )
    if rebuilt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{slug}' not found",
        )
    await session.commit()
    return rebuilt
