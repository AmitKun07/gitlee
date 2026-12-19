from fastapi import APIRouter, Response, status

from app.schemas.health import LiveHealthResponse, ReadyHealthResponse
from app.services.health import HealthService

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=LiveHealthResponse, summary="Liveness probe")
async def health_live() -> LiveHealthResponse:
    """Confirm the API process is running."""
    return HealthService().get_liveness()


@router.get(
    "/health/ready",
    response_model=ReadyHealthResponse,
    summary="Readiness probe",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadyHealthResponse}},
)
async def health_ready(response: Response) -> ReadyHealthResponse:
    """Confirm required dependencies (PostgreSQL and Redis) are reachable."""
    is_ready, payload = await HealthService().get_readiness()
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return payload
