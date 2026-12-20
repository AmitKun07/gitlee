from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.models.session import AnonymousSession
from app.repositories.comparison import ComparisonRepository
from app.repositories.exceptions import ProfileNotFoundError
from app.schemas.comparison import ComparisonRequest, ComparisonResponse
from app.services.comparison import ComparisonService

router = APIRouter(prefix="/compare", tags=["comparison"])


def get_comparison_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> ComparisonService:
    """Provide session-scoped ComparisonService wired with repository and Redis cache."""
    return ComparisonService(
        repository=ComparisonRepository(session, session_scope_id=current_session.id),
        cache=CacheStore(),
    )


@router.post(
    "",
    response_model=ComparisonResponse,
    summary="Compare two Gitlee developers across GitHub, LeetCode, or unified activity",
)
async def compare_developers(
    payload: ComparisonRequest,
    service: ComparisonService = Depends(get_comparison_service),
) -> ComparisonResponse:
    """Compare two developer profiles across persisted GitHub, LeetCode, and unified metrics."""
    try:
        return await service.compare_developers(payload)
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
