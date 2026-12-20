from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.cache.keys import CacheKeys
from app.core.analytics_metrics import (
    ANALYTICS_METRIC_DEFINITIONS,
    build_daily_trends,
    build_monthly_distribution,
    build_named_distribution,
    build_weekday_distribution,
    build_weekly_trends,
    compute_consistency_metrics,
    compute_development_activity_metrics,
    resolve_observed_coverage_bounds,
)
from app.schemas.activity import ActivityCoverageSchema, ProviderCoverageItem
from app.schemas.common import DailyActivityRecord
from app.services.analytics import AnalyticsService


def _make_profile(
    *,
    slug: str = "amit",
    timezone_name: str = "Asia/Kolkata",
    has_github: bool = True,
    has_leetcode: bool = True,
    gh_synced: bool = True,
    lc_synced: bool = True,
) -> SimpleNamespace:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    gh = (
        SimpleNamespace(
            id=uuid4(),
            username="amit-gh",
            display_name="Amit GH",
            avatar_url=None,
            bio="Engineer",
            profile_url="https://github.com/amit-gh",
            public_repos=24,
            followers=120,
            following=18,
            last_synced_at=now if gh_synced else None,
        )
        if has_github
        else None
    )
    lc = (
        SimpleNamespace(
            id=uuid4(),
            username="amit-lc",
            display_name="Amit LC",
            avatar_url=None,
            bio=None,
            country="IN",
            github_url=None,
            profile_url="https://leetcode.com/u/amit-lc/",
            ranking=4200,
            total_solved=150,
            easy_solved=70,
            medium_solved=65,
            hard_solved=15,
            accepted_submissions=200,
            total_submissions=280,
            acceptance_rate=71.43,
            last_synced_at=now if lc_synced else None,
        )
        if has_leetcode
        else None
    )
    return SimpleNamespace(
        id=uuid4(),
        slug=slug,
        display_name="Amit Kumar",
        timezone=timezone_name,
        avatar_url=None,
        bio="Backend dev",
        github_profile=gh,
        leetcode_profile=lc,
        created_at=now,
        updated_at=now,
    )


def test_metric_definitions_are_unique_and_complete() -> None:
    keys = [defn.key for defn in ANALYTICS_METRIC_DEFINITIONS]
    assert len(keys) == len(set(keys))
    assert "active_day_ratio" in keys
    assert "github_contributions" in keys
    assert "leetcode_total_solved" in keys
    for defn in ANALYTICS_METRIC_DEFINITIONS:
        assert defn.formula
        assert defn.source
        assert defn.unit
        assert defn.coverage_requirement
        assert defn.missing_data_handling


def test_coverage_bounds_and_consistency_never_count_unknown_history_as_inactive() -> None:
    # Request Dec 1..10 (10 days), but observed coverage is only Dec 6..10 (5 days).
    coverage = ActivityCoverageSchema(
        github=ProviderCoverageItem(
            connected=True,
            synced=True,
            coverage_start=date(2026, 12, 6),
            coverage_end=date(2026, 12, 10),
        ),
        leetcode=ProviderCoverageItem(connected=False, synced=False),
    )
    obs = resolve_observed_coverage_bounds(coverage, date(2026, 12, 1), date(2026, 12, 10))
    assert obs == (date(2026, 12, 6), date(2026, 12, 10))

    records = [
        DailyActivityRecord(
            activity_date=date(2026, 12, 6),
            github_count=3,
            leetcode_count=0,
            total_activity=3,
            activity_type="github",
        ),
        DailyActivityRecord(
            activity_date=date(2026, 12, 9),
            github_count=5,
            leetcode_count=0,
            total_activity=5,
            activity_type="github",
        ),
        DailyActivityRecord(
            activity_date=date(2026, 12, 10),
            github_count=2,
            leetcode_count=0,
            total_activity=2,
            activity_type="github",
        ),
    ]
    monthly = build_monthly_distribution(records, date(2026, 12, 1), date(2026, 12, 10))
    activity = compute_development_activity_metrics(
        records=records,
        monthly_distribution=monthly,
        coverage=coverage,
        from_date=date(2026, 12, 1),
        to_date=date(2026, 12, 10),
    )
    assert activity.observed_coverage_days == 5
    assert activity.active_days == 3
    assert activity.inactive_days_within_coverage == 2
    assert activity.daily_average_over_coverage == 2.0
    assert activity.most_active_day == date(2026, 12, 9)
    assert activity.most_active_day_count == 5

    consistency = compute_consistency_metrics(
        records_in_range=records,
        all_records=records,
        coverage=coverage,
        from_date=date(2026, 12, 1),
        to_date=date(2026, 12, 10),
        reference_date=date(2026, 12, 10),
    )
    # 3 active out of 5 observed days = 0.6; Dec 7-8 is a 2-day gap (not Dec 1-5!)
    assert consistency.observed_coverage_days == 5
    assert consistency.active_days_in_coverage == 3
    assert consistency.inactive_days_in_coverage == 2
    assert consistency.active_day_ratio == 0.6
    assert consistency.longest_inactivity_gap_days == 2
    assert len(consistency.gaps) == 1
    assert consistency.gaps[0].start_date == date(2026, 12, 7)
    assert consistency.gaps[0].end_date == date(2026, 12, 8)
    assert consistency.current_streak == 2
    assert consistency.longest_streak == 2


def test_unsynced_coverage_returns_null_ratios_instead_of_zero() -> None:
    coverage = ActivityCoverageSchema(
        github=ProviderCoverageItem(connected=True, synced=False, limitation="Missing token"),
        leetcode=ProviderCoverageItem(connected=False, synced=False),
    )
    consistency = compute_consistency_metrics(
        records_in_range=[],
        all_records=[],
        coverage=coverage,
        from_date=date(2026, 12, 1),
        to_date=date(2026, 12, 10),
        reference_date=date(2026, 12, 10),
    )
    assert consistency.observed_coverage_days == 0
    assert consistency.inactive_days_in_coverage is None
    assert consistency.active_day_ratio is None
    assert consistency.weekly_consistency_ratio is None
    assert consistency.monthly_consistency_ratio is None
    assert consistency.longest_inactivity_gap_days is None


def test_time_distributions_and_named_percentages() -> None:
    records = [
        DailyActivityRecord(
            activity_date=date(2026, 12, 7),  # Monday
            github_count=4,
            leetcode_count=2,
            total_activity=6,
            activity_type="both",
        ),
        DailyActivityRecord(
            activity_date=date(2026, 12, 14),  # Next Monday
            github_count=1,
            leetcode_count=0,
            total_activity=1,
            activity_type="github",
        ),
    ]
    daily = build_daily_trends(records, date(2026, 12, 7), date(2026, 12, 14))
    assert len(daily) == 8
    assert daily[0].intensity == 3
    assert daily[1].total_activity == 0

    weekly = build_weekly_trends(records, date(2026, 12, 7), date(2026, 12, 14))
    assert len(weekly) == 2
    assert weekly[0].total_activity == 6
    assert weekly[1].total_activity == 1

    weekdays = build_weekday_distribution(records, date(2026, 12, 7), date(2026, 12, 14))
    assert weekdays[0].label == "Mon"
    assert weekdays[0].total_activity == 7
    assert weekdays[0].active_days == 2

    named = build_named_distribution({"PushEvent": 3, "PullRequestEvent": 1})
    assert named[0].name == "PushEvent"
    assert named[0].percentage == 75.0


@pytest.mark.asyncio
async def test_analytics_service_overview_providers_and_cache() -> None:
    profile = _make_profile()
    daily_rows = [
        SimpleNamespace(
            activity_date=date(2026, 12, 18),
            github_count=4,
            leetcode_count=2,
            total_activity=6,
        ),
        SimpleNamespace(
            activity_date=date(2026, 12, 19),
            github_count=2,
            leetcode_count=1,
            total_activity=3,
        ),
    ]
    repo = AsyncMock()
    repo.get_developer_by_slug.return_value = profile
    repo.list_daily_activities.return_value = daily_rows
    repo.get_github_coverage_bounds.return_value = (date(2026, 12, 18), date(2026, 12, 19))
    repo.get_github_daily_totals.return_value = {
        date(2026, 12, 18): 4,
        date(2026, 12, 19): 2,
    }
    repo.get_github_event_breakdown.return_value = (
        5,
        {"PushEvent": 4, "PullRequestEvent": 1},
        {"amit/gitlee": 5},
    )
    repo.get_leetcode_coverage_bounds.return_value = (
        datetime(2026, 12, 18, 9, 0, tzinfo=UTC),
        datetime(2026, 12, 19, 10, 0, tzinfo=UTC),
    )
    repo.get_leetcode_daily_counts.return_value = {
        date(2026, 12, 18): 2,
        date(2026, 12, 19): 1,
    }
    repo.get_leetcode_submission_breakdown.return_value = (
        3,
        2,
        {"Accepted": 2, "Wrong Answer": 1},
        {"python3": 2, "cpp": 1},
    )

    cache = AsyncMock()
    cache.get_json.return_value = None

    service = AnalyticsService(repository=repo, cache=cache)
    overview = await service.get_overview(
        "amit", from_date=date(2026, 12, 18), to_date=date(2026, 12, 19)
    )
    assert overview is not None
    assert overview.activity.total_recorded_contributions == 9
    assert overview.activity.both_days == 2
    assert overview.github.total_contributions == 6
    assert overview.github.recent_events_count == 5
    assert overview.github.language_distribution_available is False
    assert overview.leetcode.recorded_submissions_in_range == 3
    assert overview.leetcode.recorded_acceptance_rate_in_range == 66.67
    assert len(overview.data_availability) == 6
    cache.set_json.assert_awaited_once()
    written_key = cache.set_json.call_args.args[0]
    assert written_key == CacheKeys.analytics_overview("amit", "2026-12-18", "2026-12-19")

    # Verify other sub-endpoints & validation
    trends = await service.get_trends(
        "amit", from_date=date(2026, 12, 18), to_date=date(2026, 12, 19)
    )
    assert trends is not None and len(trends.daily_trend) == 2

    consistency = await service.get_consistency(
        "amit", from_date=date(2026, 12, 18), to_date=date(2026, 12, 19)
    )
    assert consistency is not None and consistency.consistency.active_day_ratio == 1.0

    gh_analytics = await service.get_github_analytics(
        "amit", from_date=date(2026, 12, 18), to_date=date(2026, 12, 19)
    )
    assert gh_analytics is not None
    assert gh_analytics.github.repository_distribution[0].name == "amit/gitlee"

    lc_analytics = await service.get_leetcode_analytics(
        "amit", from_date=date(2026, 12, 18), to_date=date(2026, 12, 19)
    )
    assert lc_analytics is not None
    assert lc_analytics.leetcode.recorded_language_distribution[0].name == "python3"


@pytest.mark.asyncio
async def test_analytics_service_not_found_and_invalid_ranges() -> None:
    repo = AsyncMock()
    repo.get_developer_by_slug.return_value = None
    service = AnalyticsService(repository=repo, cache=None)
    assert await service.get_overview("missing") is None

    with pytest.raises(ValueError, match="from_date"):
        AnalyticsService.resolve_period(date(2026, 12, 10), date(2026, 12, 1))
    with pytest.raises(ValueError, match="731"):
        AnalyticsService.resolve_period(date(2024, 1, 1), date(2026, 12, 1))
