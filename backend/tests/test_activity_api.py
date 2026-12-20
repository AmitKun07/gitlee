from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_current_session
from app.api.v1.endpoints.activity import get_activity_service
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.main import app
from app.schemas.activity import (
    ActivityCoverageSchema,
    ActivityDateRange,
    ActivityDayItem,
    ActivityRebuildResponse,
    ActivityStreaksResponse,
    ActivitySummaryMetrics,
    ActivitySummaryResponse,
    DeveloperIdentitySummary,
    ProviderCoverageItem,
    StreakSummaryMetrics,
    UnifiedCalendarResponse,
)


def _sample_coverage() -> ActivityCoverageSchema:
    now = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
    return ActivityCoverageSchema(
        github=ProviderCoverageItem(
            connected=True,
            synced=True,
            last_synced_at=now,
            coverage_start=date(2026, 12, 1),
            coverage_end=date(2026, 12, 19),
            history_complete=True,
        ),
        leetcode=ProviderCoverageItem(
            connected=True,
            synced=True,
            last_synced_at=now,
            coverage_start=date(2026, 12, 18),
            coverage_end=date(2026, 12, 19),
            history_complete=False,
            limitation="LeetCode recentSubmissionList exposes a bounded recent submission window.",
        ),
    )


def _sample_calendar_response() -> UnifiedCalendarResponse:
    return UnifiedCalendarResponse(
        developer=DeveloperIdentitySummary(
            slug="amit",
            display_name="Amit Kumar",
            timezone="Asia/Kolkata",
        ),
        range=ActivityDateRange(start_date=date(2026, 12, 1), end_date=date(2026, 12, 19)),
        summary=ActivitySummaryMetrics(
            github_total=5,
            leetcode_total=3,
            total_activity=8,
            active_days=1,
            github_only_days=0,
            leetcode_only_days=0,
            both_days=1,
            average_per_active_day=8.0,
            most_active_date=date(2026, 12, 19),
            most_active_count=8,
        ),
        days=[
            ActivityDayItem(
                date=date(2026, 12, 19),
                timezone="Asia/Kolkata",
                github_count=5,
                leetcode_count=3,
                total_activity=8,
                activity_type="both",
                intensity=3,
            )
        ],
        coverage=_sample_coverage(),
    )


async def test_activity_calendar_summary_and_streaks_endpoints() -> None:
    service = AsyncMock()
    service.get_activity_calendar.return_value = _sample_calendar_response()
    service.get_activity_summary.return_value = ActivitySummaryResponse(
        developer=DeveloperIdentitySummary(
            slug="amit", display_name="Amit Kumar", timezone="Asia/Kolkata"
        ),
        range=ActivityDateRange(start_date=date(2026, 12, 1), end_date=date(2026, 12, 19)),
        summary=_sample_calendar_response().summary,
        streaks=StreakSummaryMetrics(
            current_streak=1,
            longest_streak=4,
            github_longest_streak=3,
            leetcode_longest_streak=2,
            total_active_days=6,
            last_active_date=date(2026, 12, 19),
            timezone="Asia/Kolkata",
        ),
        coverage=_sample_coverage(),
    )
    service.get_activity_streaks.return_value = ActivityStreaksResponse(
        developer=DeveloperIdentitySummary(
            slug="amit", display_name="Amit Kumar", timezone="Asia/Kolkata"
        ),
        streaks=StreakSummaryMetrics(
            current_streak=1,
            longest_streak=4,
            github_longest_streak=3,
            leetcode_longest_streak=2,
            total_active_days=6,
            last_active_date=date(2026, 12, 19),
            timezone="Asia/Kolkata",
        ),
        coverage=_sample_coverage(),
    )

    app.dependency_overrides[get_activity_service] = lambda: service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            cal_res = await client.get(
                "/api/v1/activity/amit/calendar?start_date=2026-12-01&end_date=2026-12-19"
            )
            sum_res = await client.get(
                "/api/v1/activity/amit/summary?start_date=2026-12-01&end_date=2026-12-19"
            )
            stk_res = await client.get("/api/v1/activity/amit/streaks")
    finally:
        app.dependency_overrides.clear()

    assert cal_res.status_code == 200
    assert cal_res.json()["days"][0]["activity_type"] == "both"
    assert cal_res.json()["days"][0]["intensity"] == 3
    assert cal_res.json()["coverage"]["leetcode"]["history_complete"] is False

    assert sum_res.status_code == 200
    assert sum_res.json()["summary"]["total_activity"] == 8
    assert sum_res.json()["streaks"]["current_streak"] == 1

    assert stk_res.status_code == 200
    assert stk_res.json()["streaks"]["longest_streak"] == 4


async def test_activity_endpoints_validation_and_not_found() -> None:
    service = AsyncMock()
    service.get_activity_calendar.return_value = None
    service.get_activity_summary.return_value = None
    service.get_activity_streaks.return_value = None

    app.dependency_overrides[get_activity_service] = lambda: service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            invalid_slug = await client.get("/api/v1/activity/bad_slug!/calendar")
            bad_range = await client.get(
                "/api/v1/activity/amit/summary?start_date=2026-12-20&end_date=2026-12-01"
            )
            missing_cal = await client.get("/api/v1/activity/unknown/calendar")
            missing_sum = await client.get("/api/v1/activity/unknown/summary")
            missing_stk = await client.get("/api/v1/activity/unknown/streaks")
    finally:
        app.dependency_overrides.clear()

    assert invalid_slug.status_code == 422
    assert bad_range.status_code == 422
    assert missing_cal.status_code == 404
    assert missing_sum.status_code == 404
    assert missing_stk.status_code == 404


async def test_activity_rebuild_endpoint_sync_and_async() -> None:
    session = AsyncMock()

    async def fake_session():
        yield session

    service = AsyncMock()
    service.rebuild_developer_activity.return_value = ActivityRebuildResponse(
        developer_slug="amit",
        status="completed",
        timezone="Asia/Kolkata",
        range=ActivityDateRange(start_date=date(2026, 12, 1), end_date=date(2026, 12, 19)),
        days_updated=12,
    )
    service.get_developer_identity.return_value = DeveloperIdentitySummary(
        slug="amit", display_name="Amit Kumar", timezone="Asia/Kolkata"
    )

    app.dependency_overrides[get_db_session] = fake_session
    app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(id=uuid4())
    app.dependency_overrides[get_activity_service] = lambda: service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            sync_res = await client.post(
                "/api/v1/activity/amit/rebuild",
                json={"start_date": "2026-12-01", "end_date": "2026-12-19"},
            )
            with patch(
                "app.api.v1.endpoints.activity.rebuild_developer_activity_task.delay",
                return_value=MagicMock(id="celery-task-99"),
            ):
                async_res = await client.post(
                    "/api/v1/activity/amit/rebuild",
                    json={"async_execution": True},
                )
            too_wide = await client.post(
                "/api/v1/activity/amit/rebuild",
                json={"start_date": "2020-01-01", "end_date": "2026-12-19"},
            )
    finally:
        app.dependency_overrides.clear()

    assert sync_res.status_code == 200
    assert sync_res.json()["days_updated"] == 12
    session.commit.assert_awaited_once()

    assert async_res.status_code == 202
    assert async_res.json()["status"] == "queued"
    assert async_res.json()["task_id"] == "celery-task-99"

    assert too_wide.status_code == 422


async def test_activity_calendar_endpoint_uses_redis_cache() -> None:
    sample = _sample_calendar_response()
    cache = AsyncMock(spec=CacheStore)
    cache.get_json.return_value = sample.model_dump(mode="json")

    profile_repo = AsyncMock()
    profile_repo.get_by_slug.return_value = MagicMock(
        slug="amit", display_name="Amit Kumar", timezone="Asia/Kolkata"
    )
    daily_repo = AsyncMock()

    from app.services.activity import ActivityService

    real_service = ActivityService(
        profile_repo=profile_repo,
        github_activity_repo=AsyncMock(),
        leetcode_submission_repo=AsyncMock(),
        daily_activity_repo=daily_repo,
        cache=cache,
    )
    app.dependency_overrides[get_activity_service] = lambda: real_service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res = await client.get("/api/v1/activity/amit/calendar")
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    assert res.json()["summary"]["total_activity"] == 8
    daily_repo.list_calendar.assert_not_awaited()
