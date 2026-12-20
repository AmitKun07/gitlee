from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.cache.keys import CacheKeys
from app.repositories.exceptions import ProfileNotFoundError
from app.schemas.comparison import ComparisonRequest
from app.services.comparison import ComparisonService


def _make_profile(
    *,
    slug: str,
    tz: str = "UTC",
    has_gh: bool = True,
    has_lc: bool = True,
    gh_synced: bool = True,
    lc_synced: bool = True,
) -> SimpleNamespace:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    gh = (
        SimpleNamespace(
            id=uuid4(),
            username=f"{slug}-gh",
            avatar_url=None,
            public_repos=15 if slug == "alice" else 8,
            followers=40 if slug == "alice" else 10,
            following=5,
            last_synced_at=now if gh_synced else None,
        )
        if has_gh
        else None
    )
    lc = (
        SimpleNamespace(
            id=uuid4(),
            username=f"{slug}-lc",
            avatar_url=None,
            ranking=1200 if slug == "alice" else 4800,
            total_solved=220 if slug == "alice" else 110,
            easy_solved=100 if slug == "alice" else 60,
            medium_solved=90 if slug == "alice" else 40,
            hard_solved=30 if slug == "alice" else 10,
            accepted_submissions=300 if slug == "alice" else 150,
            acceptance_rate=72.5 if slug == "alice" else 65.0,
            last_synced_at=now if lc_synced else None,
        )
        if has_lc
        else None
    )
    return SimpleNamespace(
        id=uuid4(),
        slug=slug,
        display_name=slug.title(),
        timezone=tz,
        avatar_url=None,
        github_profile=gh,
        leetcode_profile=lc,
    )


async def test_comparison_service_full_mode_and_cache() -> None:
    alice = _make_profile(slug="alice", tz="Asia/Kolkata")
    bob = _make_profile(slug="bob", tz="UTC")

    repo = AsyncMock()
    repo.get_profiles_pair.return_value = (alice, bob)
    repo.get_github_coverage_bounds.side_effect = [
        (date(2026, 12, 1), date(2026, 12, 19)),
        (date(2026, 12, 1), date(2026, 12, 19)),
    ]
    repo.get_leetcode_coverage_bounds.side_effect = [
        (datetime(2026, 12, 18, 12, 0, tzinfo=UTC), datetime(2026, 12, 19, 12, 0, tzinfo=UTC)),
        (datetime(2026, 12, 18, 12, 0, tzinfo=UTC), datetime(2026, 12, 19, 12, 0, tzinfo=UTC)),
    ]
    repo.get_github_daily_totals.side_effect = [
        {date(2026, 12, 18): 5, date(2026, 12, 19): 4},
        {date(2026, 12, 18): 2},
    ]
    repo.get_leetcode_daily_submission_counts.side_effect = [
        {date(2026, 12, 19): 3},
        {date(2026, 12, 18): 1},
    ]
    repo.list_daily_activities.side_effect = [
        [
            SimpleNamespace(
                activity_date=date(2026, 12, 18),
                github_count=5,
                leetcode_count=0,
                timezone="Asia/Kolkata",
            ),
            SimpleNamespace(
                activity_date=date(2026, 12, 19),
                github_count=4,
                leetcode_count=3,
                timezone="Asia/Kolkata",
            ),
        ],
        [
            SimpleNamespace(
                activity_date=date(2026, 12, 18),
                github_count=2,
                leetcode_count=1,
                timezone="UTC",
            ),
        ],
    ]

    cache = AsyncMock()
    cache.get_json.return_value = None

    service = ComparisonService(repository=repo, cache=cache)
    req = ComparisonRequest(
        developer_a="alice",
        developer_b="bob",
        mode="full",
        from_date=date(2026, 12, 1),
        to_date=date(2026, 12, 19),
    )
    res = await service.compare_developers(req)

    assert res.mode == "full"
    assert res.data_coverage.timezones_differ is True
    assert res.sections.github is not None
    assert res.sections.leetcode is not None
    assert res.sections.activity is not None

    gh_metrics = {m.metric: m for m in res.sections.github.metrics}
    assert gh_metrics["recorded_contributions"].developer_a_value == 9
    assert gh_metrics["recorded_contributions"].developer_b_value == 2
    assert gh_metrics["recorded_contributions"].outcome == "developer_a"

    lc_metrics = {m.metric: m for m in res.sections.leetcode.metrics}
    assert lc_metrics["ranking"].outcome == "developer_a"
    assert lc_metrics["recorded_submissions"].status == "partial"

    act_metrics = {m.metric: m for m in res.sections.activity.metrics}
    assert act_metrics["total_activity"].developer_a_value == 12
    assert act_metrics["total_activity"].developer_b_value == 3
    assert act_metrics["longest_streak"].developer_a_value == 2
    assert act_metrics["longest_streak"].developer_b_value == 1

    cache.set_json.assert_awaited_once()
    expected_key = CacheKeys.comparison("alice", "bob", "full", "2026-12-01", "2026-12-19")
    assert cache.set_json.call_args.args[0] == expected_key

    # Second call served directly from Redis cache hit without querying repository
    cache.get_json.return_value = res.model_dump(mode="json")
    repo.get_profiles_pair.reset_mock()
    cached_res = await service.compare_developers(req)
    assert cached_res.comparison_id == res.comparison_id
    repo.get_profiles_pair.assert_not_awaited()


async def test_comparison_service_handles_missing_and_disconnected_profiles() -> None:
    alice = _make_profile(slug="alice", has_gh=True, has_lc=False)
    bob = _make_profile(slug="bob", has_gh=False, has_lc=False)

    repo = AsyncMock()
    repo.get_profiles_pair.return_value = (alice, None)
    service = ComparisonService(repository=repo, cache=None)

    with pytest.raises(ProfileNotFoundError, match="'bob'"):
        await service.compare_developers(ComparisonRequest(developer_a="alice", developer_b="bob"))

    repo.get_profiles_pair.return_value = (alice, bob)
    repo.get_github_coverage_bounds.return_value = (date(2026, 12, 1), date(2026, 12, 19))
    repo.get_github_daily_totals.return_value = {date(2026, 12, 18): 5}
    repo.list_daily_activities.return_value = []

    res = await service.compare_developers(
        ComparisonRequest(
            developer_a="alice",
            developer_b="bob",
            mode="github",
            from_date=date(2026, 12, 1),
            to_date=date(2026, 12, 19),
        )
    )
    assert res.sections.github is not None
    assert res.sections.leetcode is None
    assert res.sections.activity is None

    gh_metrics = {m.metric: m for m in res.sections.github.metrics}
    assert gh_metrics["public_repos"].status == "not_connected"
    assert gh_metrics["public_repos"].outcome == "not_comparable"
    assert gh_metrics["recorded_contributions"].developer_b_value is None
    assert gh_metrics["recorded_contributions"].status == "not_connected"
