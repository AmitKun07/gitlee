import contextlib

from fastapi import APIRouter, HTTPException, Response, status

from app.core.config import get_settings
from app.core.metrics import metrics_registry
from app.db.session import engine
from app.schemas.health import LiveHealthResponse, ReadyHealthResponse
from app.services.health import HealthService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=ReadyHealthResponse, summary="Overall readiness status")
async def health_root(response: Response) -> ReadyHealthResponse:
    """Confirm required dependencies (PostgreSQL and Redis) are reachable."""
    is_ready, payload = await HealthService().get_readiness()
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return payload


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


@router.get(
    "/metrics",
    summary="Operational Prometheus metrics exposition",
    response_class=Response,
)
async def prometheus_metrics() -> Response:
    """Expose sanitized operational counters and DB pool gauges."""
    settings = get_settings()
    if not settings.gitlee_metrics_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Metrics disabled")

    gauges: dict[str, float] = {}
    pool = getattr(engine, "pool", None)
    if pool is not None:
        for attr, metric_name in (
            ("size", "gitlee_db_pool_size"),
            ("checkedout", "gitlee_db_pool_checkedout"),
            ("checkedin", "gitlee_db_pool_checkedin"),
            ("overflow", "gitlee_db_pool_overflow"),
        ):
            fn = getattr(pool, attr, None)
            if callable(fn):
                with contextlib.suppress(Exception):
                    gauges[metric_name] = float(fn())

    body = metrics_registry.render_prometheus(gauges=gauges)
    return Response(content=body, media_type="text/plain; version=0.0.4; charset=utf-8")
