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
    GitHubEventRepository,
    LeetCodeSubmissionRepository,
)
from app.repositories.profile import ProfileRepository
from app.schemas.profile import (
    GitHubContributionsResponse,
    GitHubProfileResponse,
    GitHubRecentActivityResponse,
)
from app.services.activity import ActivityService
from app.services.profile import ProfileService

router = APIRouter(prefix="/github", tags=["github"])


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
        github_event_repo=GitHubEventRepository(session),
        cache=CacheStore(),
    )


@router.get(
    "/{username}/profile",
    response_model=GitHubProfileResponse,
    summary="Retrieve persisted GitHub profile",
)
async def get_github_profile(
    username: str,
    service: ProfileService = Depends(get_profile_service),
) -> GitHubProfileResponse:
    """Return persisted GitHub profile metadata for a username."""
    profile = await service.get_github_profile(username)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"GitHub profile '{username}' not found. Trigger a sync first.",
        )
    return profile


@router.get(
    "/{username}/contributions",
    response_model=GitHubContributionsResponse,
    summary="Retrieve persisted GitHub contributions",
)
async def get_github_contributions(
    username: str,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    service: ActivityService = Depends(get_activity_service),
) -> GitHubContributionsResponse:
    """Return persisted GitHub daily contribution counts for a username."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date",
        )
    contributions = await service.get_github_contributions(
        username, start_date=start_date, end_date=end_date
    )
    if contributions is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"GitHub profile '{username}' not found. Trigger a sync first.",
        )
    return contributions


@router.get(
    "/{username}/activity",
    response_model=GitHubRecentActivityResponse,
    summary="Retrieve persisted recent GitHub repository events",
)
async def get_github_activity(
    username: str,
    limit: int = Query(default=30, ge=1, le=100),
    service: ActivityService = Depends(get_activity_service),
) -> GitHubRecentActivityResponse:
    """Return persisted recent GitHub public events with repository and commit info."""
    activity = await service.get_github_activity(username, limit=limit)
    if activity is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"GitHub profile '{username}' not found. Trigger a sync first.",
        )
    return activity
