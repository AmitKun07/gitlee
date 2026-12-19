from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.cache.keys import CacheKeys
from app.schemas.common import (
    DailyActivityRecord,
    GitHubActivityRecord,
    GitHubProfileData,
    LeetCodeProfileData,
    LeetCodeStatsRecord,
    LeetCodeSubmissionRecord,
)
from app.services.activity import ActivityService
from app.services.normalization import (
    aggregate_daily_activities,
    calculate_activity_intensity,
    classify_activity_type,
    compute_activity_streaks,
    compute_activity_summary,
)
from app.services.profile import ProfileService
from app.services.sync import SyncOrchestrationService
from app.tasks.jobs.sync import rebuild_developer_activity_task


def _make_dev_profile(
    *,
    slug: str = "amit",
    timezone_name: str = "UTC",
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
            bio=None,
            profile_url="https://github.com/amit-gh",
            public_repos=10,
            followers=5,
            following=2,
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
            country=None,
            github_url=None,
            profile_url="https://leetcode.com/u/amit-lc/",
            ranking=1000,
            total_solved=50,
            easy_solved=25,
            medium_solved=20,
            hard_solved=5,
            accepted_submissions=60,
            total_submissions=80,
            acceptance_rate=75.0,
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
        bio=None,
        github_profile=gh,
        leetcode_profile=lc,
        created_at=now,
        updated_at=now,
    )


def test_intensity_and_activity_type_classification() -> None:
    assert classify_activity_type(0, 0) == "none"
    assert classify_activity_type(3, 0) == "github"
    assert classify_activity_type(0, 2) == "leetcode"
    assert classify_activity_type(1, 1) == "both"

    assert calculate_activity_intensity(0) == 0
    assert calculate_activity_intensity(1) == 1
    assert calculate_activity_intensity(2) == 1
    assert calculate_activity_intensity(3) == 2
    assert calculate_activity_intensity(5) == 2
    assert calculate_activity_intensity(6) == 3
    assert calculate_activity_intensity(10) == 3
    assert calculate_activity_intensity(11) == 4
    assert calculate_activity_intensity(42) == 4


def test_aggregation_handles_dst_leap_day_and_timezone_boundaries() -> None:
    # Leap day: 2024-02-29T20:00:00Z is still Feb 29 in UTC, Mar 1 in Asia/Kolkata
    leap_sub = LeetCodeSubmissionRecord(
        submission_id="leap-1",
        problem_title="Leap Day",
        status="Wrong Answer",
        submitted_at=datetime(2024, 2, 29, 20, 0, tzinfo=UTC),
    )
    utc_rows = aggregate_daily_activities([], [leap_sub], timezone_name="UTC")
    ist_rows = aggregate_daily_activities([], [leap_sub], timezone_name="Asia/Kolkata")
    assert utc_rows[0].activity_date == date(2024, 2, 29)
    assert utc_rows[0].leetcode_count == 1
    assert ist_rows[0].activity_date == date(2024, 3, 1)
    assert ist_rows[0].leetcode_count == 1

    # DST transition in America/New_York: 2026-11-01 04:30 UTC == 00:30 EDT (same Nov 1)
    # vs 2026-11-02 04:30 UTC == 2026-11-01 23:30 EST (still Nov 1 after fall back!)
    dst_subs = [
        LeetCodeSubmissionRecord(
            submission_id="dst-1",
            problem_title="Spring Forward",
            status="Accepted",
            submitted_at=datetime(2026, 3, 8, 4, 30, tzinfo=UTC),  # 23:30 EST Mar 7
        ),
        LeetCodeSubmissionRecord(
            submission_id="dst-2",
            problem_title="Fall Back 1",
            status="Accepted",
            submitted_at=datetime(2026, 11, 1, 4, 30, tzinfo=UTC),  # 00:30 EDT Nov 1
        ),
        LeetCodeSubmissionRecord(
            submission_id="dst-3",
            problem_title="Fall Back 2",
            status="Accepted",
            submitted_at=datetime(2026, 11, 2, 4, 30, tzinfo=UTC),  # 23:30 EST Nov 1
        ),
    ]
    ny_rows = aggregate_daily_activities([], dst_subs, timezone_name="America/New_York")
    assert [(r.activity_date, r.leetcode_count) for r in ny_rows] == [
        (date(2026, 3, 7), 1),
        (date(2026, 11, 1), 2),
    ]


def test_aggregation_inclusive_bounds_and_empty_range() -> None:
    gh = [
        GitHubActivityRecord(date=date(2026, 12, 17), contribution_count=1),
        GitHubActivityRecord(date=date(2026, 12, 18), contribution_count=4),
        GitHubActivityRecord(date=date(2026, 12, 19), contribution_count=2),
        GitHubActivityRecord(date=date(2026, 12, 20), contribution_count=9),
    ]
    ranged = aggregate_daily_activities(
        gh,
        [],
        timezone_name="UTC",
        start_date=date(2026, 12, 18),
        end_date=date(2026, 12, 19),
    )
    assert [r.activity_date for r in ranged] == [date(2026, 12, 18), date(2026, 12, 19)]

    empty = aggregate_daily_activities(
        gh,
        [],
        timezone_name="UTC",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 5),
    )
    assert empty == []


def test_summary_and_streaks_ignore_future_dates() -> None:
    records = [
        DailyActivityRecord(
            activity_date=date(2026, 12, 15),
            github_count=3,
            leetcode_count=0,
            total_activity=3,
            activity_type="github",
        ),
        DailyActivityRecord(
            activity_date=date(2026, 12, 16),
            github_count=0,
            leetcode_count=0,
            total_activity=0,
            activity_type="none",
        ),
        DailyActivityRecord(
            activity_date=date(2026, 12, 17),
            github_count=2,
            leetcode_count=1,
            total_activity=3,
            activity_type="both",
        ),
        DailyActivityRecord(
            activity_date=date(2026, 12, 18),
            github_count=0,
            leetcode_count=4,
            total_activity=4,
            activity_type="leetcode",
        ),
        # Future date must not count toward streaks
        DailyActivityRecord(
            activity_date=date(2026, 12, 25),
            github_count=9,
            leetcode_count=1,
            total_activity=10,
            activity_type="both",
        ),
    ]
    summary = compute_activity_summary(records[:4])
    assert summary.github_total == 5
    assert summary.leetcode_total == 5
    assert summary.total_activity == 10
    assert summary.active_days == 3
    assert summary.github_only_days == 1
    assert summary.leetcode_only_days == 1
    assert summary.both_days == 1
    assert summary.average_per_active_day == 3.33
    assert summary.most_active_date == date(2026, 12, 18)
    assert summary.most_active_count == 4

    # Reference Dec 19: today (Dec 19) is empty, yesterday (Dec 18) + Dec 17 => current streak 2
    streaks = compute_activity_streaks(
        records, timezone_name="UTC", reference_date=date(2026, 12, 19)
    )
    assert streaks.current_streak == 2
    assert streaks.longest_streak == 2
    assert streaks.github_longest_streak == 1
    assert streaks.leetcode_longest_streak == 2
    assert streaks.total_active_days == 3
    assert streaks.last_active_date == date(2026, 12, 18)
    assert streaks.based_on_recorded_activity is True


async def test_rebuild_idempotency_unlinked_exclusion_and_coverage() -> None:
    profile = _make_dev_profile(timezone_name="Asia/Kolkata", has_github=True, has_leetcode=True)
    gh_rows = [
        SimpleNamespace(
            activity_date=date(2026, 12, 18),
            contribution_count=4,
            contribution_type="total",
        ),
        SimpleNamespace(
            activity_date=date(2026, 12, 18),
            contribution_count=12,
            contribution_type="PushEvent",
        ),
    ]
    lc_rows = [
        SimpleNamespace(
            provider_submission_id="sub-1",
            problem_title="Two Sum",
            problem_slug="two-sum",
            difficulty="Easy",
            status="Accepted",
            language="python3",
            # 20:00 UTC on Dec 18 == 01:30 IST on Dec 19
            submitted_at=datetime(2026, 12, 18, 20, 0, tzinfo=UTC),
        )
    ]

    profile_repo = AsyncMock()
    profile_repo.get_by_slug.return_value = profile
    gh_repo = AsyncMock()
    gh_repo.list_for_profile.return_value = gh_rows
    gh_repo.get_coverage_bounds.return_value = (date(2026, 12, 18), date(2026, 12, 18))
    lc_repo = AsyncMock()
    lc_repo.list_for_calendar.return_value = lc_rows
    lc_repo.get_coverage_bounds.return_value = (
        datetime(2026, 12, 18, 20, 0, tzinfo=UTC),
        datetime(2026, 12, 18, 20, 0, tzinfo=UTC),
    )
    daily_repo = AsyncMock()
    daily_repo.upsert_daily_activities.return_value = 2
    cache = AsyncMock()

    service = ActivityService(
        profile_repo=profile_repo,
        github_activity_repo=gh_repo,
        leetcode_submission_repo=lc_repo,
        daily_activity_repo=daily_repo,
        cache=cache,
    )

    first = await service.rebuild_developer_activity("amit")
    second = await service.rebuild_developer_activity("amit")
    assert first is not None and second is not None
    assert first.days_updated == 2
    assert second.days_updated == 2

    first_records = daily_repo.upsert_daily_activities.call_args_list[0].args[1]
    second_records = daily_repo.upsert_daily_activities.call_args_list[1].args[1]
    assert first_records == second_records
    assert [(r.activity_date, r.github_count, r.leetcode_count) for r in first_records] == [
        (date(2026, 12, 18), 4, 0),
        (date(2026, 12, 19), 0, 1),
    ]
    assert daily_repo.delete_stale_for_range.await_count == 2
    cache.delete_pattern.assert_awaited_with(CacheKeys.activity_pattern("amit"))

    # Simulate GitHub unlinked: historical gh_rows ignored and stale Dec 18 row cleared
    profile.github_profile = None
    daily_repo.upsert_daily_activities.return_value = 1
    after_unlink = await service.rebuild_developer_activity("amit")
    assert after_unlink is not None and after_unlink.days_updated == 1
    latest_records = daily_repo.upsert_daily_activities.call_args_list[-1].args[1]
    assert [(r.activity_date, r.github_count, r.leetcode_count) for r in latest_records] == [
        (date(2026, 12, 19), 0, 1)
    ]
    assert daily_repo.delete_stale_for_range.call_args_list[-1].kwargs["keep_dates"] == {
        date(2026, 12, 19)
    }

    coverage = await service.get_activity_coverage(profile)
    assert coverage.github.connected is False
    assert coverage.leetcode.connected is True
    assert coverage.leetcode.history_complete is False
    assert coverage.leetcode.coverage_start == date(2026, 12, 19)


async def test_coverage_marks_github_unsynced_when_no_contribution_rows() -> None:
    profile = _make_dev_profile(has_github=True, has_leetcode=False, gh_synced=True)
    gh_repo = AsyncMock()
    gh_repo.get_coverage_bounds.return_value = (None, None)
    service = ActivityService(
        profile_repo=AsyncMock(),
        github_activity_repo=gh_repo,
        leetcode_submission_repo=AsyncMock(),
        daily_activity_repo=AsyncMock(),
    )
    coverage = await service.get_activity_coverage(profile)
    assert coverage.github.connected is True
    assert coverage.github.history_complete is False
    assert "GITHUB_TOKEN" in (coverage.github.limitation or "")


async def test_profile_service_hooks_trigger_rebuild_on_timezone_and_link_unlink() -> None:
    profile = _make_dev_profile(timezone_name="UTC")
    updated_profile = _make_dev_profile(timezone_name="Asia/Kolkata")
    repo = AsyncMock()
    repo.get_by_slug.return_value = profile
    repo.get_by_id.return_value = profile
    repo.update_profile.return_value = updated_profile
    repo.get_github_profile_by_username.return_value = None
    repo.get_leetcode_profile_by_username.return_value = None

    activity_service = AsyncMock()
    service = ProfileService(repository=repo, cache=AsyncMock(), activity_service=activity_service)

    await service.update_developer_profile(
        "amit", timezone_name="Asia/Kolkata", fields_set={"timezone"}
    )
    activity_service.rebuild_developer_activity.assert_awaited_once_with("amit")

    # Non-timezone edit only invalidates cache
    updated_same_tz = _make_dev_profile(timezone_name="UTC")
    repo.update_profile.return_value = updated_same_tz
    await service.update_developer_profile(
        "amit", display_name="Amit 2", fields_set={"display_name"}
    )
    activity_service.invalidate_activity_cache.assert_awaited_once_with("amit")

    # Unlink GitHub and LeetCode trigger rebuild
    await service.unlink_github_account("amit")
    await service.unlink_leetcode_account("amit")
    assert activity_service.rebuild_developer_activity.await_count == 3

    # Link GitHub and LeetCode trigger rebuild
    profile.github_profile = None
    profile.leetcode_profile = None
    gh_adapter = AsyncMock()
    gh_adapter.get_profile_details.return_value = GitHubProfileData(
        username="amit-gh", profile_url="https://github.com/amit-gh"
    )
    lc_adapter = AsyncMock()
    lc_adapter.get_profile_details.return_value = LeetCodeProfileData(
        username="amit-lc", profile_url="https://leetcode.com/u/amit-lc/"
    )
    lc_stats = AsyncMock()
    lc_stats.get_statistics.return_value = LeetCodeStatsRecord(
        username="amit-lc", total_solved=10
    )

    await service.link_github_account("amit", "amit-gh", gh_adapter)
    await service.link_leetcode_account("amit", "amit-lc", lc_adapter, lc_stats)
    assert activity_service.rebuild_developer_activity.await_count == 5


async def test_sync_orchestrator_does_not_fail_provider_sync_when_rebuild_raises() -> None:
    profile = _make_dev_profile(timezone_name="UTC")
    profile_repo = AsyncMock()
    profile_repo.get_or_create.return_value = profile
    profile_repo.upsert_github_profile.return_value = profile.github_profile

    gh_activity_repo = AsyncMock()
    gh_activity_repo.upsert_activities.return_value = 1

    sync_job_repo = AsyncMock()
    created_job = SimpleNamespace(id=uuid4(), status="pending", records_processed=0)
    succeeded_job = SimpleNamespace(id=created_job.id, status="succeeded", records_processed=2)
    sync_job_repo.create_job.return_value = created_job
    sync_job_repo.mark_succeeded.return_value = succeeded_job

    activity_service = AsyncMock()
    activity_service.rebuild_daily_calendar.side_effect = RuntimeError("transient db blip")

    orchestrator = SyncOrchestrationService(
        profile_repo=profile_repo,
        github_activity_repo=gh_activity_repo,
        leetcode_submission_repo=AsyncMock(),
        sync_job_repo=sync_job_repo,
        activity_service=activity_service,
        github_event_repo=AsyncMock(),
    )

    gh_profile_adapter = AsyncMock()
    gh_profile_adapter.get_profile_details.return_value = GitHubProfileData(
        username="amit-gh", profile_url="https://github.com/amit-gh"
    )
    gh_contrib_adapter = AsyncMock()
    gh_contrib_adapter.get_contributions.return_value = [
        GitHubActivityRecord(date=date(2026, 12, 18), contribution_count=3)
    ]

    result = await orchestrator.sync_github_user(
        developer_slug="amit",
        github_username="amit-gh",
        profile_adapter=gh_profile_adapter,
        contribution_adapter=gh_contrib_adapter,
        include_activity=False,
    )
    assert result.status == "succeeded"
    sync_job_repo.mark_failed.assert_not_awaited()


def test_celery_rebuild_task_configuration_and_dispatch() -> None:
    assert rebuild_developer_activity_task.name == "gitlee.tasks.rebuild_developer_activity"
    assert rebuild_developer_activity_task.acks_late is True
    assert rebuild_developer_activity_task.max_retries == 3

    fake_result = MagicMock(id="task-rebuild-123")
    with patch.object(rebuild_developer_activity_task, "delay", return_value=fake_result) as mocked:
        dispatched = rebuild_developer_activity_task.delay("amit", "2026-01-01", "2026-12-31")
        assert dispatched.id == "task-rebuild-123"
        mocked.assert_called_once_with("amit", "2026-01-01", "2026-12-31")


async def test_get_github_activity_maps_github_event_columns() -> None:
    profile_repo = AsyncMock()
    profile_repo.get_github_profile_by_username.return_value = SimpleNamespace(
        id=uuid4(), username="amit-gh"
    )
    event_repo = AsyncMock()
    event_repo.list_recent_for_profile.return_value = [
        SimpleNamespace(
            provider_event_id="evt-100",
            event_type="PushEvent",
            repo_name="amit-gh/gitlee",
            occurred_at=datetime(2026, 12, 19, 10, 0, tzinfo=UTC),
            branch="main",
            commit_count=1,
            commits_json=[{"sha": "abc1234", "message": "fix: event mapping"}],
        )
    ]

    service = ActivityService(
        profile_repo=profile_repo,
        github_activity_repo=AsyncMock(),
        leetcode_submission_repo=AsyncMock(),
        daily_activity_repo=AsyncMock(),
        github_event_repo=event_repo,
        cache=None,
    )
    res = await service.get_github_activity("amit-gh", limit=10)
    assert res is not None
    assert res.total_events == 1
    assert res.items[0].branch == "main"
    assert res.items[0].commits[0].sha == "abc1234"
