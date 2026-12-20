from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

from httpx import ASGITransport, AsyncClient

from app.api.v1.endpoints.comparison import get_comparison_service
from app.main import app
from app.repositories.exceptions import ProfileNotFoundError
from app.schemas.activity import ActivityCoverageSchema, ProviderCoverageItem
from app.schemas.comparison import (
    ComparedDeveloperInfo,
    ComparedDevelopersPair,
    ComparisonDataCoverage,
    ComparisonMetric,
    ComparisonPeriod,
    ComparisonResponse,
    ComparisonSections,
    GitHubComparisonSection,
)


def _sample_comparison_response() -> ComparisonResponse:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    cov = ActivityCoverageSchema(
        github=ProviderCoverageItem(
            connected=True,
            synced=True,
            last_synced_at=now,
            coverage_start=date(2026, 12, 1),
            coverage_end=date(2026, 12, 19),
            history_complete=True,
        ),
        leetcode=ProviderCoverageItem(connected=False, synced=False, history_complete=False),
    )
    return ComparisonResponse(
        comparison_id="cmp-1",
        mode="github",
        period=ComparisonPeriod(from_date=date(2026, 12, 1), to_date=date(2026, 12, 19)),
        developers=ComparedDevelopersPair(
            developer_a=ComparedDeveloperInfo(
                slug="alice",
                display_name="Alice",
                timezone="UTC",
                github_connected=True,
                github_username="alice-gh",
                leetcode_connected=False,
            ),
            developer_b=ComparedDeveloperInfo(
                slug="bob",
                display_name="Bob",
                timezone="UTC",
                github_connected=True,
                github_username="bob-gh",
                leetcode_connected=False,
            ),
        ),
        sections=ComparisonSections(
            github=GitHubComparisonSection(
                metrics=[
                    ComparisonMetric(
                        metric="public_repos",
                        label="Public repositories",
                        developer_a_value=15,
                        developer_b_value=10,
                        difference=5,
                        difference_percentage=50.0,
                        unit="repositories",
                        status="available",
                        outcome="developer_a",
                    )
                ]
            )
        ),
        data_coverage=ComparisonDataCoverage(
            developer_a=cov,
            developer_b=cov,
            timezones_differ=False,
            timezone_alignment_note="Both developers use timezone UTC.",
        ),
        generated_at=now,
    )


async def test_compare_endpoint_success_and_validation() -> None:
    service = AsyncMock()
    service.compare_developers.return_value = _sample_comparison_response()

    app.dependency_overrides[get_comparison_service] = lambda: service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            ok_res = await client.post(
                "/api/v1/compare",
                json={
                    "developer_a": "alice",
                    "developer_b": "bob",
                    "mode": "github",
                    "from_date": "2026-12-01",
                    "to_date": "2026-12-19",
                },
            )
            same_dev = await client.post(
                "/api/v1/compare",
                json={"developer_a": "alice", "developer_b": "alice", "mode": "full"},
            )
            bad_mode = await client.post(
                "/api/v1/compare",
                json={"developer_a": "alice", "developer_b": "bob", "mode": "invalid_mode"},
            )
            bad_dates = await client.post(
                "/api/v1/compare",
                json={
                    "developer_a": "alice",
                    "developer_b": "bob",
                    "mode": "full",
                    "from_date": "2026-12-20",
                    "to_date": "2026-12-01",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert ok_res.status_code == 200
    assert ok_res.json()["mode"] == "github"
    assert ok_res.json()["sections"]["github"]["metrics"][0]["difference"] == 5

    assert same_dev.status_code == 422
    assert bad_mode.status_code == 422
    assert bad_dates.status_code == 422


async def test_compare_endpoint_returns_404_when_developer_missing() -> None:
    service = AsyncMock()
    service.compare_developers.side_effect = ProfileNotFoundError(
        "Developer profile 'unknown' not found"
    )
    app.dependency_overrides[get_comparison_service] = lambda: service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res = await client.post(
                "/api/v1/compare",
                json={"developer_a": "alice", "developer_b": "unknown", "mode": "full"},
            )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 404
    assert "unknown" in res.json()["detail"]
