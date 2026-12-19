from unittest.mock import AsyncMock, patch

from httpx import AsyncClient


async def test_health_live(async_client: AsyncClient) -> None:
    response = await async_client.get("/health/live")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "live"
    assert payload["service"] == "Gitlee API"
    assert "timestamp" in payload


async def test_health_ready_up(async_client: AsyncClient) -> None:
    with (
        patch("app.services.health.check_database_health", AsyncMock(return_value=(True, None))),
        patch("app.services.health.redis_manager.ping", AsyncMock(return_value=(True, None))),
    ):
        response = await async_client.get("/health/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["checks"]["database"]["status"] == "up"
    assert payload["checks"]["redis"]["status"] == "up"


async def test_health_ready_degraded_returns_503(async_client: AsyncClient) -> None:
    with (
        patch(
            "app.services.health.check_database_health",
            AsyncMock(return_value=(False, "connection refused")),
        ),
        patch("app.services.health.redis_manager.ping", AsyncMock(return_value=(True, None))),
    ):
        response = await async_client.get("/health/ready")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "not_ready"
    assert payload["checks"]["database"]["status"] == "down"
    assert payload["checks"]["database"]["detail"] == "connection refused"
    assert payload["checks"]["redis"]["status"] == "up"


async def test_api_v1_health(async_client: AsyncClient) -> None:
    with (
        patch("app.services.health.check_database_health", AsyncMock(return_value=(True, None))),
        patch("app.services.health.redis_manager.ping", AsyncMock(return_value=(True, None))),
    ):
        response = await async_client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["checks"]["database"]["status"] == "up"
    assert payload["checks"]["redis"]["status"] == "up"
