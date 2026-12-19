from fastapi import APIRouter

from app.schemas.health import ApiHealthResponse
from app.services.health import HealthService

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=ApiHealthResponse, summary="API v1 health status")
async def get_v1_health() -> ApiHealthResponse:
    """Return service metadata and dependency health statuses."""
    return await HealthService().get_api_health()
