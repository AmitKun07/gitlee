from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.cache.keys import CacheKeys
from app.core.analytics_metrics import (
    build_monthly_distribution,
    build_weekday_distribution,
    compute_consistency_metrics,
    compute_development_activity_metrics,
    get_metric_definitions,
)
from app.intelligence.engine import IntelligenceEngine
from app.intelligence.service import IntelligenceService
from app.schemas.activity import (
    ActivityCoverageSchema,
    DeveloperIdentitySummary,
    ProviderCoverageItem,
)
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    AnalyticsPeriod,
    GitHubAnalyticsDetail,
    LeetCodeAnalyticsDetail,
    NamedCountItem,
)
from app.schemas.common import DailyActivityRecord


def _build_overview(
    *,
    from_date: date,
    to_date: date,
    records: list[DailyActivityRecord],
    gh_connected: bool = True,
    gh_synced: bool = True,
    gh_cov_start: date | None = date(2026, 10, 1),
    gh_cov_end: date | None = date(2026, 12, 19),
    lc_connected: bool = True,
    lc_synced: bool = True,
    lc_cov_start: date | None = date(2026, 11, 20),
    lc_cov_end: date | None = date(2026, 12, 19),
    easy_solved: int = 70,
    medium_solved: int = 75,
    hard_solved: int = 20,
    recent_submissions: int = 12,
) -> AnalyticsOverviewResponse:
    coverage = ActivityCoverageSchema(
        github=ProviderCoverageItem(
            connected=gh_connected,
            synced=gh_synced,
            coverage_start=gh_cov_start if gh_synced else None,
            coverage_end=gh_cov_end if gh_synced else None,
            limitation=None if gh_synced else "Missing GITHUB_TOKEN",
        ),
        leetcode=ProviderCoverageItem(
            connected=lc_connected,
            synced=lc_synced,
            coverage_start=lc_cov_start if lc_synced else None,
            coverage_end=lc_cov_end if lc_synced else None,
            limitation="Bounded recentSubmissionList (~20 latest items)" if lc_synced else None,
        ),
    )
    in_range = [r for r in records if from_date <= r.activity_date <= to_date]
    monthly = build_monthly_distribution(in_range, from_date, to_date)
    weekdays = build_weekday_distribution(in_range, from_date, to_date)
    activity = compute_development_activity_metrics(
        records=in_range,
        monthly_distribution=monthly,
        coverage=coverage,
        from_date=from_date,
        to_date=to_date,
    )
    consistency = compute_consistency_metrics(
        records_in_range=in_range,
        all_records=records,
        coverage=coverage,
        from_date=from_date,
        to_date=to_date,
        reference_date=to_date,
    )
    total_solved = easy_solved + medium_solved + hard_solved
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    return AnalyticsOverviewResponse(
        developer=DeveloperIdentitySummary(
            slug="amit", display_name="Amit Kumar", timezone="Asia/Kolkata"
        ),
        period=AnalyticsPeriod(
            from_date=from_date,
            to_date=to_date,
            days=(to_date - from_date).days + 1,
            timezone="Asia/Kolkata",
        ),
        coverage=coverage,
        data_availability=[],
        activity=activity,
        consistency=consistency,
        weekday_distribution=weekdays,
        monthly_distribution=monthly,
        github=GitHubAnalyticsDetail(
            connected=gh_connected,
            username="amit-gh" if gh_connected else None,
            last_synced_at=now if gh_synced else None,
            contributions_available=gh_connected and gh_synced and gh_cov_start is not None,
            total_contributions=activity.github_contributions if gh_synced else None,
            active_contribution_days=(
                sum(1 for r in in_range if r.github_count > 0) if gh_synced else None
            ),
            average_daily_contributions=2.5 if gh_synced else None,
            public_repos=15 if gh_connected else None,
            recent_events_count=8 if gh_connected else 0,
            repository_distribution=[NamedCountItem(name="amit/gitlee", count=6, percentage=75.0)]
            if gh_connected
            else [],
            language_distribution_note="Not persisted",
        ),
        leetcode=LeetCodeAnalyticsDetail(
            connected=lc_connected,
            username="amit-lc" if lc_connected else None,
            last_synced_at=now if lc_synced else None,
            total_solved=total_solved if lc_connected else None,
            easy_solved=easy_solved if lc_connected else None,
            medium_solved=medium_solved if lc_connected else None,
            hard_solved=hard_solved if lc_connected else None,
            recorded_submissions_in_range=recent_submissions if lc_connected else 0,
            recorded_accepted_in_range=8 if lc_connected and recent_submissions else 0,
            recorded_acceptance_rate_in_range=(
                66.67 if lc_connected and recent_submissions else None
            ),
            recorded_language_distribution=[
                NamedCountItem(name="python3", count=8, percentage=66.67)
            ]
            if lc_connected and recent_submissions
            else [],
        ),
        metric_definitions=get_metric_definitions(),
        generated_at=now,
    )


def test_intelligence_engine_strong_balanced_developer_with_upward_trend() -> None:
    # Prior 30 days (Oct 21..Nov 19): lower activity (1/day on 10 days = 10)
    # Current 30 days (Nov 20..Dec 19): high cadence (5/day for 25 days = 125)
    records: list[DailyActivityRecord] = []
    prior_start = date(2026, 10, 21)
    for offset in range(10):
        day = prior_start + timedelta(days=offset * 2)
        records.append(
            DailyActivityRecord(
                activity_date=day,
                github_count=1,
                leetcode_count=0,
                total_activity=1,
                activity_type="github",
            )
        )
    cur_start = date(2026, 11, 20)
    for offset in range(25):
        day = cur_start + timedelta(days=offset)
        records.append(
            DailyActivityRecord(
                activity_date=day,
                github_count=3,
                leetcode_count=2,
                total_activity=5,
                activity_type="both",
            )
        )

    overview = _build_overview(
        from_date=date(2026, 11, 20),
        to_date=date(2026, 12, 19),
        records=records,
    )
    engine = IntelligenceEngine()
    report, dev_profile = engine.evaluate(overview=overview, all_records=records)

    insight_ids = {item.id for item in report.insights}
    assert "consistency.active_ratio.strong" in insight_ids
    assert "trend.activity.increasing" in insight_ids
    assert "balance.dual_platform.healthy" in insight_ids
    assert "problem_solving.difficulty.advanced_mix" in insight_ids
    # Separate dimensions exist and NO composite developer score exists
    assert len(dev_profile.dimensions) == 4
    assert report.ai_ready_context["scoring_policy"].startswith("No synthetic composite")


def test_intelligence_engine_prevents_false_trends_when_prior_window_uncovered() -> None:
    # Coverage begins Nov 20, so Oct 21..Nov 19 has 0 covered days -> not comparable!
    records = [
        DailyActivityRecord(
            activity_date=date(2026, 11, 20) + timedelta(days=i),
            github_count=0,
            leetcode_count=2,
            total_activity=2,
            activity_type="leetcode",
        )
        for i in range(5)
    ]
    overview = _build_overview(
        from_date=date(2026, 11, 20),
        to_date=date(2026, 12, 19),
        records=records,
        gh_connected=False,
        gh_synced=False,
        lc_cov_start=date(2026, 11, 20),
        lc_cov_end=date(2026, 12, 19),
        easy_solved=80,
        medium_solved=15,
        hard_solved=5,
        recent_submissions=10,
    )
    engine = IntelligenceEngine()
    report, dev_profile = engine.evaluate(overview=overview, all_records=records)

    total_trend = next(t for t in report.trend_comparisons if t.metric == "total_recorded_activity")
    assert total_trend.comparable is False
    assert total_trend.direction == "insufficient_data"

    insight_ids = {item.id for item in report.insights}
    assert "trend.activity.increasing" not in insight_ids
    assert "problem_solving.difficulty.easy_heavy" in insight_ids
    assert "github.not_connected" in insight_ids
    assert len(dev_profile.improvements) >= 1


@pytest.mark.asyncio
async def test_intelligence_service_caches_report_and_profile() -> None:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    profile = SimpleNamespace(
        id=uuid4(),
        slug="amit",
        display_name="Amit",
        timezone="UTC",
        avatar_url=None,
        bio=None,
        github_profile=None,
        leetcode_profile=None,
        created_at=now,
        updated_at=now,
    )
    repo = AsyncMock()
    repo.get_developer_by_slug.return_value = profile
    repo.list_daily_activities.return_value = []

    cache = AsyncMock()
    cache.get_json.return_value = None

    service = IntelligenceService(repository=repo, cache=cache)
    report = await service.get_insights(
        "amit", from_date=date(2026, 12, 1), to_date=date(2026, 12, 10)
    )
    assert report is not None
    assert report.insights[0].id == "consistency.coverage.insufficient"
    assert cache.set_json.await_count == 3
    keys_written = {call.args[0] for call in cache.set_json.call_args_list}
    assert CacheKeys.analytics_overview("amit", "2026-12-01", "2026-12-10") in keys_written
    assert CacheKeys.intelligence_insights("amit", "2026-12-01", "2026-12-10") in keys_written
    assert CacheKeys.intelligence_profile("amit", "2026-12-01", "2026-12-10") in keys_written
