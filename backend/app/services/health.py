from datetime import UTC, datetime

from app.cache.redis import redis_manager
from app.core.config import Settings, get_settings
from app.db.session import check_database_health
from app.schemas.health import (
    ApiHealthResponse,
    DependencyStatus,
    LiveHealthResponse,
    ReadyHealthResponse,
)


class HealthService:
    """Evaluates service liveness, readiness, and dependency health."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def get_liveness(self) -> LiveHealthResponse:
        """Return immediate process liveness metadata."""
        return LiveHealthResponse(
            status="live",
            service=self._settings.app_name,
            version=self._settings.app_version,
            timestamp=datetime.now(UTC),
        )

    async def _collect_dependency_checks(self) -> dict[str, DependencyStatus]:
        db_ok, db_error = await check_database_health()
        redis_ok, redis_error = await redis_manager.ping()
        return {
            "database": DependencyStatus(status="up" if db_ok else "down", detail=db_error),
            "redis": DependencyStatus(status="up" if redis_ok else "down", detail=redis_error),
        }

    async def get_readiness(self) -> tuple[bool, ReadyHealthResponse]:
        """Return readiness status along with individual dependency checks."""
        checks = await self._collect_dependency_checks()
        all_up = all(check.status == "up" for check in checks.values())
        response = ReadyHealthResponse(
            status="ready" if all_up else "not_ready",
            service=self._settings.app_name,
            version=self._settings.app_version,
            checks=checks,
            timestamp=datetime.now(UTC),
        )
        return all_up, response

    async def get_api_health(self) -> ApiHealthResponse:
        """Return comprehensive API v1 health diagnostics."""
        checks = await self._collect_dependency_checks()
        all_up = all(check.status == "up" for check in checks.values())
        return ApiHealthResponse(
            status="healthy" if all_up else "degraded",
            service=self._settings.app_name,
            version=self._settings.app_version,
            environment=self._settings.environment,
            checks=checks,
            timestamp=datetime.now(UTC),
        )
