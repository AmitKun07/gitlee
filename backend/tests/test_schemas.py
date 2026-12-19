from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.schemas.common import (
    DailyActivityRecord,
    GitHubActivityRecord,
    LeetCodeSubmissionRecord,
    NormalizedDeveloperProfile,
    to_developer_local_date,
)


def test_normalized_developer_profile_validation() -> None:
    profile = NormalizedDeveloperProfile(
        username="octocat",
        display_name="The Octocat",
        avatar_url="https://avatars.githubusercontent.com/u/583231",
        profile_url="https://github.com/octocat",
        platform="github",
    )
    assert profile.platform == "github"

    with pytest.raises(ValidationError):
        NormalizedDeveloperProfile(
            username="",
            profile_url="https://github.com/octocat",
            platform="github",
        )


def test_leetcode_submission_normalizes_to_utc() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    local_dt = datetime(2026, 12, 19, 1, 30, 0, tzinfo=ist)
    record = LeetCodeSubmissionRecord(
        submission_id="sub-101",
        problem_title="Two Sum",
        difficulty="Easy",
        status="Accepted",
        submitted_at=local_dt,
    )
    assert record.submitted_at.tzinfo == UTC
    assert record.submitted_at == datetime(2026, 12, 18, 20, 0, 0, tzinfo=UTC)


def test_to_developer_local_date_timezone_shift() -> None:
    utc_dt = datetime(2026, 12, 18, 20, 30, 0, tzinfo=UTC)
    assert to_developer_local_date(utc_dt, "UTC") == date(2026, 12, 18)
    assert to_developer_local_date(utc_dt, "Asia/Kolkata") == date(2026, 12, 19)
    assert to_developer_local_date(utc_dt, "America/Los_Angeles") == date(2026, 12, 18)


def test_github_and_daily_activity_schemas() -> None:
    gh = GitHubActivityRecord(date=date(2026, 12, 18), contribution_count=7)
    daily = DailyActivityRecord(
        activity_date=gh.date,
        github_count=gh.contribution_count,
        leetcode_count=2,
        total_activity=9,
        activity_type="both",
        timezone="Asia/Kolkata",
    )
    assert daily.total_activity == 9
    assert daily.activity_type == "both"
