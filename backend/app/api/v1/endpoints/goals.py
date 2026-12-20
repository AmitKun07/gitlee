from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.models.session import AnonymousSession
from app.repositories.analytics import AnalyticsRepository
from app.repositories.exceptions import ProfileNotFoundError
from app.repositories.goals import GoalsRepository
from app.schemas.goals import (
    AchievementItemResponse,
    CreateGoalRequest,
    GoalProgressResponse,
    GoalsAndProgressSummaryResponse,
    UpdateGoalRequest,
)
from app.services.analytics import AnalyticsService
from app.services.goals import GoalsService

router = APIRouter(prefix="/profiles", tags=["goals", "achievements"])


def get_goals_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> GoalsService:
    cache = CacheStore()
    analytics_repo = AnalyticsRepository(session, session_scope_id=current_session.id)
    analytics_service = AnalyticsService(repository=analytics_repo, cache=cache)
    return GoalsService(
        goals_repo=GoalsRepository(session),
        analytics_repo=analytics_repo,
        analytics_service=analytics_service,
    )


@router.get(
    "/{slug}/progress",
    response_model=GoalsAndProgressSummaryResponse,
    summary="Retrieve goals, deterministic achievements, and progress notifications",
)
async def get_developer_progress_summary(
    slug: str,
    session: AsyncSession = Depends(get_db_session),
    service: GoalsService = Depends(get_goals_service),
) -> GoalsAndProgressSummaryResponse:
    try:
        summary = await service.get_progress_summary(slug)
        await session.commit()
        return summary
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/{slug}/goals",
    response_model=list[GoalProgressResponse],
    summary="List session-owned developer goals with evaluated progress",
)
async def list_developer_goals(
    slug: str,
    service: GoalsService = Depends(get_goals_service),
) -> list[GoalProgressResponse]:
    try:
        return await service.list_goals(slug)
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{slug}/goals",
    response_model=GoalProgressResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a measurable developer goal",
)
async def create_developer_goal(
    slug: str,
    payload: CreateGoalRequest,
    session: AsyncSession = Depends(get_db_session),
    service: GoalsService = Depends(get_goals_service),
) -> GoalProgressResponse:
    try:
        created = await service.create_goal(slug, payload)
        await session.commit()
        return created
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch(
    "/{slug}/goals/{goal_id}",
    response_model=GoalProgressResponse,
    summary="Update a developer goal",
)
async def update_developer_goal(
    slug: str,
    goal_id: UUID,
    payload: UpdateGoalRequest,
    session: AsyncSession = Depends(get_db_session),
    service: GoalsService = Depends(get_goals_service),
) -> GoalProgressResponse:
    try:
        updated = await service.update_goal(slug, goal_id, payload)
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    await session.commit()
    return updated


@router.delete(
    "/{slug}/goals/{goal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a developer goal",
)
async def delete_developer_goal(
    slug: str,
    goal_id: UUID,
    session: AsyncSession = Depends(get_db_session),
    service: GoalsService = Depends(get_goals_service),
) -> Response:
    try:
        deleted = await service.delete_goal(slug, goal_id)
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{slug}/achievements",
    response_model=list[AchievementItemResponse],
    summary="Evaluate and return deterministic developer achievements with evidence",
)
async def list_developer_achievements(
    slug: str,
    session: AsyncSession = Depends(get_db_session),
    service: GoalsService = Depends(get_goals_service),
) -> list[AchievementItemResponse]:
    try:
        achievements = await service.evaluate_achievements(slug)
        await session.commit()
        return achievements
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
