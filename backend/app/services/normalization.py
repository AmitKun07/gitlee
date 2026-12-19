from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.repositories.activity import build_submission_dedup_key
from app.schemas.activity import ActivitySummaryMetrics, StreakSummaryMetrics
from app.schemas.common import (
    ActivityType,
    DailyActivityRecord,
    GitHubActivityRecord,
    LeetCodeSubmissionRecord,
    to_developer_local_date,
)


def classify_activity_type(github_count: int, leetcode_count: int) -> ActivityType:
    """Classify the daily activity source into none, github, leetcode, or both."""
    if github_count > 0 and leetcode_count > 0:
        return "both"
    if github_count > 0:
        return "github"
    if leetcode_count > 0:
        return "leetcode"
    return "none"


def calculate_activity_intensity(total_activity: int) -> int:
    """Map total daily activity count deterministically to heatmap intensity 0..4."""
    if total_activity <= 0:
        return 0
    if total_activity <= 2:
        return 1
    if total_activity <= 5:
        return 2
    if total_activity <= 10:
        return 3
    return 4


def deduplicate_submissions(
    submissions: list[LeetCodeSubmissionRecord],
) -> list[LeetCodeSubmissionRecord]:
    """Remove duplicate LeetCode submissions using deterministic dedup keys."""
    seen: set[str] = set()
    unique: list[LeetCodeSubmissionRecord] = []
    for item in submissions:
        key = build_submission_dedup_key(item)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def aggregate_daily_activities(
    github_activities: list[GitHubActivityRecord],
    leetcode_submissions: list[LeetCodeSubmissionRecord],
    *,
    timezone_name: str = "UTC",
    accepted_only: bool = False,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[DailyActivityRecord]:
    """Aggregate GitHub contribution totals and LeetCode submissions into local daily records.

    - GitHub counts use only ``contribution_type == "total"`` from the GraphQL contribution
      calendar so event breakdowns or other categories are never double-counted.
    - LeetCode submissions are deduplicated, converted from UTC into ``timezone_name``, and
      counted across all recorded submissions (or accepted-only if explicitly requested).
    """
    github_by_date: dict[date, int] = {}
    for entry in github_activities:
        if entry.contribution_type != "total":
            continue
        if start_date is not None and entry.date < start_date:
            continue
        if end_date is not None and entry.date > end_date:
            continue
        github_by_date[entry.date] = max(
            github_by_date.get(entry.date, 0), entry.contribution_count
        )

    leetcode_by_date: dict[date, int] = defaultdict(int)
    for submission in deduplicate_submissions(leetcode_submissions):
        if accepted_only and submission.status.strip().lower() != "accepted":
            continue
        local_date = to_developer_local_date(submission.submitted_at, timezone_name)
        if start_date is not None and local_date < start_date:
            continue
        if end_date is not None and local_date > end_date:
            continue
        leetcode_by_date[local_date] += 1

    all_dates = sorted(set(github_by_date) | set(leetcode_by_date))
    results: list[DailyActivityRecord] = []
    for activity_date in all_dates:
        gh_count = github_by_date.get(activity_date, 0)
        lc_count = leetcode_by_date.get(activity_date, 0)
        total = gh_count + lc_count
        results.append(
            DailyActivityRecord(
                activity_date=activity_date,
                github_count=gh_count,
                leetcode_count=lc_count,
                total_activity=total,
                activity_type=classify_activity_type(gh_count, lc_count),
                timezone=timezone_name,
            )
        )
    return results


def compute_activity_summary(records: list[DailyActivityRecord]) -> ActivitySummaryMetrics:
    """Compute cross-platform summary metrics from daily activity records."""
    github_total = 0
    leetcode_total = 0
    active_days = 0
    github_only_days = 0
    leetcode_only_days = 0
    both_days = 0
    most_active_date: date | None = None
    most_active_count = 0

    for rec in records:
        github_total += rec.github_count
        leetcode_total += rec.leetcode_count
        if rec.total_activity > 0:
            active_days += 1
            if rec.github_count > 0 and rec.leetcode_count > 0:
                both_days += 1
            elif rec.github_count > 0:
                github_only_days += 1
            elif rec.leetcode_count > 0:
                leetcode_only_days += 1

            if rec.total_activity > most_active_count or (
                rec.total_activity == most_active_count
                and most_active_date is not None
                and rec.activity_date > most_active_date
            ):
                most_active_count = rec.total_activity
                most_active_date = rec.activity_date

    total_activity = github_total + leetcode_total
    avg = round(total_activity / active_days, 2) if active_days > 0 else 0.0
    return ActivitySummaryMetrics(
        github_total=github_total,
        leetcode_total=leetcode_total,
        total_activity=total_activity,
        active_days=active_days,
        github_only_days=github_only_days,
        leetcode_only_days=leetcode_only_days,
        both_days=both_days,
        average_per_active_day=avg,
        most_active_date=most_active_date,
        most_active_count=most_active_count,
    )


def _longest_consecutive_run(active_dates: set[date]) -> int:
    if not active_dates:
        return 0
    sorted_dates = sorted(active_dates)
    best = 1
    current = 1
    for prev, curr in zip(sorted_dates, sorted_dates[1:], strict=False):
        if curr == prev + timedelta(days=1):
            current += 1
            best = max(best, current)
        else:
            current = 1
    return best


def compute_activity_streaks(
    records: list[DailyActivityRecord],
    *,
    timezone_name: str = "UTC",
    reference_date: date | None = None,
) -> StreakSummaryMetrics:
    """Compute current and longest streaks in the developer's local timezone.

    Future dates relative to ``reference_date`` (today in ``timezone_name``) are ignored.
    Current streak counts consecutive active days ending today, or ending yesterday if today
    has no recorded activity yet.
    """
    today_local = reference_date or datetime.now(ZoneInfo(timezone_name)).date()

    active_dates = {
        rec.activity_date
        for rec in records
        if rec.total_activity > 0 and rec.activity_date <= today_local
    }
    github_dates = {
        rec.activity_date
        for rec in records
        if rec.github_count > 0 and rec.activity_date <= today_local
    }
    leetcode_dates = {
        rec.activity_date
        for rec in records
        if rec.leetcode_count > 0 and rec.activity_date <= today_local
    }

    current_streak = 0
    if active_dates:
        cursor = (
            today_local
            if today_local in active_dates
            else (
                today_local - timedelta(days=1)
                if (today_local - timedelta(days=1)) in active_dates
                else None
            )
        )
        while cursor is not None and cursor in active_dates:
            current_streak += 1
            cursor = cursor - timedelta(days=1)

    last_active_date = max(active_dates) if active_dates else None
    return StreakSummaryMetrics(
        current_streak=current_streak,
        longest_streak=_longest_consecutive_run(active_dates),
        github_longest_streak=_longest_consecutive_run(github_dates),
        leetcode_longest_streak=_longest_consecutive_run(leetcode_dates),
        total_active_days=len(active_dates),
        last_active_date=last_active_date,
        timezone=timezone_name,
        based_on_recorded_activity=True,
    )
