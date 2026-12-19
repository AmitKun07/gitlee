from datetime import UTC, date, datetime

from app.schemas.common import GitHubActivityRecord, LeetCodeSubmissionRecord
from app.services.normalization import aggregate_daily_activities, deduplicate_submissions


def test_deduplicate_submissions_by_id_and_composite_key() -> None:
    ts = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)
    items = [
        LeetCodeSubmissionRecord(
            submission_id="sub-1",
            problem_title="Two Sum",
            status="Accepted",
            submitted_at=ts,
        ),
        LeetCodeSubmissionRecord(
            submission_id="sub-1",
            problem_title="Two Sum",
            status="Accepted",
            submitted_at=ts,
        ),
        LeetCodeSubmissionRecord(
            submission_id=None,
            problem_title="Valid Parentheses",
            status="Accepted",
            submitted_at=ts,
        ),
        LeetCodeSubmissionRecord(
            submission_id=None,
            problem_title="Valid Parentheses",
            status="Accepted",
            submitted_at=ts,
        ),
    ]
    deduped = deduplicate_submissions(items)
    assert len(deduped) == 2


def test_aggregate_daily_activities_with_timezone_and_semantics() -> None:
    gh_records = [
        GitHubActivityRecord(
            date=date(2026, 12, 18), contribution_count=4, contribution_type="total"
        ),
        GitHubActivityRecord(
            date=date(2026, 12, 18), contribution_count=2, contribution_type="PushEvent"
        ),
        GitHubActivityRecord(
            date=date(2026, 12, 19), contribution_count=1, contribution_type="total"
        ),
    ]
    # 20:00 UTC on Dec 18 is 01:30 IST on Dec 19 in Asia/Kolkata (+05:30)
    lc_submissions = [
        LeetCodeSubmissionRecord(
            submission_id="1",
            problem_title="Two Sum",
            status="Accepted",
            submitted_at=datetime(2026, 12, 18, 20, 0, 0, tzinfo=UTC),
        ),
        LeetCodeSubmissionRecord(
            submission_id="1",
            problem_title="Two Sum",
            status="Accepted",
            submitted_at=datetime(2026, 12, 18, 20, 0, 0, tzinfo=UTC),
        ),
        LeetCodeSubmissionRecord(
            submission_id="2",
            problem_title="3Sum",
            status="Wrong Answer",
            submitted_at=datetime(2026, 12, 18, 20, 5, 0, tzinfo=UTC),
        ),
    ]

    daily = aggregate_daily_activities(
        gh_records, lc_submissions, timezone_name="Asia/Kolkata", accepted_only=True
    )
    assert len(daily) == 2

    day1, day2 = daily
    assert day1.activity_date == date(2026, 12, 18)
    assert day1.github_count == 4
    assert day1.leetcode_count == 0
    assert day1.activity_type == "github"

    assert day2.activity_date == date(2026, 12, 19)
    assert day2.github_count == 1
    assert day2.leetcode_count == 1
    assert day2.total_activity == 2
    assert day2.activity_type == "both"
    assert day2.timezone == "Asia/Kolkata"

    all_subs = aggregate_daily_activities(gh_records, lc_submissions, timezone_name="Asia/Kolkata")
    assert all_subs[1].leetcode_count == 2
    assert all_subs[1].total_activity == 3
    assert all_subs[1].activity_type == "both"
