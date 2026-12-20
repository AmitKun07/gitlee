from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.endpoints.analytics import get_analytics_service
from app.api.v1.endpoints.intelligence import get_intelligence_service
from app.intelligence import IntelligenceService
from app.main import app
from app.services.analytics import AnalyticsService


def _mock_analytics_repo(*, found: bool = True) -> AsyncMock:
    repo = AsyncMock()
    if not found:
        repo.get_developer_by_slug.return_value = None
        return repo

    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    profile = SimpleNamespace(
        id=uuid4(),
        slug="amit",
        display_name="Amit Kumar",
        timezone="Asia/Kolkata",
        avatar_url=None,
        bio="Backend dev",
        github_profile=SimpleNamespace(
            id=uuid4(),
            username="amit-gh",
            display_name="Amit GH",
            avatar_url=None,
            bio="Engineer",
            profile_url="https://github.com/amit-gh",
            public_repos=24,
            followers=100,
            following=10,
            last_synced_at=now,
        ),
        leetcode_profile=SimpleNamespace(
            id=uuid4(),
            username="amit-lc",
            display_name="Amit LC",
            avatar_url=None,
            bio=None,
            country="IN",
            github_url=None,
            profile_url="https://leetcode.com/u/amit-lc/",
            ranking=5000,
            total_solved=120,
            easy_solved=50,
            medium_solved=55,
            hard_solved=15,
            accepted_submissions=160,
            total_submissions=220,
            acceptance_rate=72.73,
            last_synced_at=now,
        ),
        created_at=now,
        updated_at=now,
    )
    repo.get_developer_by_slug.return_value = profile
    repo.list_daily_activities.return_value = [
        SimpleNamespace(
            activity_date=date(2026, 12, 18),
            github_count=3,
            leetcode_count=2,
            total_activity=5,
        ),
        SimpleNamespace(
            activity_date=date(2026, 12, 19),
            github_count=4,
            leetcode_count=1,
            total_activity=5,
        ),
    ]
    repo.get_github_coverage_bounds.return_value = (date(2026, 12, 18), date(2026, 12, 19))
    repo.get_github_daily_totals.return_value = {
        date(2026, 12, 18): 3,
        date(2026, 12, 19): 4,
    }
    repo.get_github_event_breakdown.return_value = (3, {"PushEvent": 3}, {"amit/gitlee": 3})
    repo.get_leetcode_coverage_bounds.return_value = (
        datetime(2026, 12, 18, 9, 0, tzinfo=UTC),
        datetime(2026, 12, 19, 9, 0, tzinfo=UTC),
    )
    repo.get_leetcode_daily_counts.return_value = {
        date(2026, 12, 18): 2,
        date(2026, 12, 19): 1,
    }
    repo.get_leetcode_submission_breakdown.return_value = (
        3,
        2,
        {"Accepted": 2, "Wrong Answer": 1},
        {"python3": 3},
    )
    return repo


@pytest.mark.asyncio
async def test_analytics_and_intelligence_endpoints_success() -> None:
    repo = _mock_analytics_repo(found=True)
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(
        repository=repo, cache=None
    )
    app.dependency_overrides[get_intelligence_service] = lambda: IntelligenceService(
        repository=repo, cache=None
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            params = {"from_date": "2026-12-18", "to_date": "2026-12-19"}
            overview = await client.get("/api/v1/analytics/amit/overview", params=params)
            assert overview.status_code == 200
            assert overview.json()["activity"]["total_recorded_contributions"] == 10

            trends = await client.get("/api/v1/analytics/amit/trends", params=params)
            assert trends.status_code == 200
            assert len(trends.json()["daily_trend"]) == 2

            consistency = await client.get("/api/v1/analytics/amit/consistency", params=params)
            assert consistency.status_code == 200
            assert consistency.json()["consistency"]["active_day_ratio"] == 1.0

            github_ep = await client.get("/api/v1/analytics/amit/github", params=params)
            assert github_ep.status_code == 200
            assert github_ep.json()["github"]["total_contributions"] == 7

            leetcode_ep = await client.get("/api/v1/analytics/amit/leetcode", params=params)
            assert leetcode_ep.status_code == 200
            assert leetcode_ep.json()["leetcode"]["recorded_submissions_in_range"] == 3

            insights_ep = await client.get("/api/v1/intelligence/amit/insights", params=params)
            assert insights_ep.status_code == 200
            assert len(insights_ep.json()["insights"]) >= 1

            profile_ep = await client.get(
                "/api/v1/intelligence/amit/development-profile", params=params
            )
            assert profile_ep.status_code == 200
            assert len(profile_ep.json()["dimensions"]) == 4
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_analytics_and_intelligence_endpoints_error_cases() -> None:
    repo = _mock_analytics_repo(found=False)
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(
        repository=repo, cache=None
    )
    app.dependency_overrides[get_intelligence_service] = lambda: IntelligenceService(
        repository=repo, cache=None
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            not_found = await client.get("/api/v1/analytics/unknown-dev/overview")
            assert not_found.status_code == 404

            bad_slug = await client.get("/api/v1/intelligence/bad_slug!/insights")
            assert bad_slug.status_code == 422

            bad_range = await client.get(
                "/api/v1/analytics/amit/trends",
                params={"from_date": "2026-12-20", "to_date": "2026-12-10"},
            )
            assert bad_range.status_code in (404, 422)
    finally:
        app.dependency_overrides.clear()

    repo_found = _mock_analytics_repo(found=True)
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(
        repository=repo_found, cache=None
    )
    app.dependency_overrides[get_intelligence_service] = lambda: IntelligenceService(
        repository=repo_found, cache=None
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            invalid_dates = await client.get(
                "/api/v1/intelligence/amit/development-profile",
                params={"from_date": "2026-12-20", "to_date": "2026-12-10"},
            )
            assert invalid_dates.status_code == 422
    finally:
        app.dependency_overrides.clear()
