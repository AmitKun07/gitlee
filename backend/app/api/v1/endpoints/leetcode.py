from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.models.session import AnonymousSession
from app.repositories.activity import (
    DailyActivityRepository,
    GitHubActivityRepository,
    LeetCodeSubmissionRepository,
)
from app.repositories.profile import ProfileRepository
from app.schemas.profile import (
    LeetCodeProfileResponse,
    LeetCodeStatisticsResponse,
    LeetCodeSubmissionsResponse,
)
from app.services.activity import ActivityService
from app.services.profile import ProfileService

router = APIRouter(prefix="/leetcode", tags=["leetcode"])


def get_profile_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> ProfileService:
    """Provide session-scoped ProfileService wired with repository and Redis cache."""
    return ProfileService(
        repository=ProfileRepository(session, session_scope_id=current_session.id),
        cache=CacheStore(),
    )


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
        cache=CacheStore(),
    )


@router.get(
    "/{username}/profile",
    response_model=LeetCodeProfileResponse,
    summary="Retrieve persisted LeetCode profile",
)
async def get_leetcode_profile(
    username: str,
    service: ProfileService = Depends(get_profile_service),
) -> LeetCodeProfileResponse:
    """Return persisted LeetCode profile metadata and stats for a username."""
    profile = await service.get_leetcode_profile(username)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"LeetCode profile '{username}' not found. Trigger a sync first.",
        )
    return profile


@router.get(
    "/{username}/submissions",
    response_model=LeetCodeSubmissionsResponse,
    summary="Retrieve persisted LeetCode submissions",
)
async def get_leetcode_submissions(
    username: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    difficulty: str | None = Query(default=None),
    submission_status: str | None = Query(default=None, alias="status"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    service: ActivityService = Depends(get_activity_service),
) -> LeetCodeSubmissionsResponse:
    """Return filtered and paginated persisted LeetCode submissions for a username."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date",
        )
    submissions = await service.get_leetcode_submissions(
        username,
        limit=limit,
        offset=offset,
        difficulty=difficulty,
        status=submission_status,
        start_date=start_date,
        end_date=end_date,
    )
    if submissions is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"LeetCode profile '{username}' not found. Trigger a sync first.",
        )
    return submissions


@router.get(
    "/{username}/statistics",
    response_model=LeetCodeStatisticsResponse,
    summary="Retrieve persisted LeetCode problem-solving statistics",
)
async def get_leetcode_statistics(
    username: str,
    service: ProfileService = Depends(get_profile_service),
) -> LeetCodeStatisticsResponse:
    """Return normalized solved problem counts, ranking, and acceptance statistics."""
    stats = await service.get_leetcode_statistics(username)
    if stats is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"LeetCode profile '{username}' not found. Trigger a sync first.",
        )
    return stats
