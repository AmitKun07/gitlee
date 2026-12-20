from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.repositories.activity import build_submission_dedup_key
from app.schemas.activity import (
    ActivityCoverageSchema,
    ActivitySummaryMetrics,
    ProviderCoverageItem,
    StreakSummaryMetrics,
)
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


def build_activity_coverage(
    *,
    developer_timezone: str,
    github_connected: bool,
    github_last_synced_at: datetime | None,
    github_bounds: tuple[date | None, date | None],
    leetcode_connected: bool,
    leetcode_last_synced_at: datetime | None,
    leetcode_bounds: tuple[datetime | None, datetime | None],
    start_date: date | None = None,
    end_date: date | None = None,
) -> ActivityCoverageSchema:
    """Build truthful provider coverage metadata from persisted bounds and sync timestamps."""
    if not github_connected:
        gh_coverage = ProviderCoverageItem(
            connected=False,
            synced=False,
            history_complete=False,
            limitation="GitHub account is not connected.",
        )
    else:
        gh_start, gh_end = github_bounds
        gh_synced = github_last_synced_at is not None
        has_contrib_rows = gh_start is not None and gh_end is not None
        if not gh_synced:
            gh_complete: bool | None = False
            gh_note: str | None = "GitHub account connected but not yet synchronized."
        elif not has_contrib_rows:
            gh_complete = False
            gh_note = (
                "No GitHub contribution calendar records persisted "
                "(contributions sync or GITHUB_TOKEN may be required)."
            )
        elif start_date is not None and end_date is not None:
            gh_complete = gh_start <= start_date and gh_end >= end_date
            gh_note = (
                None
                if gh_complete
                else "Persisted GitHub contribution history covers only part of requested range."
            )
        else:
            gh_complete = True
            gh_note = None

        gh_coverage = ProviderCoverageItem(
            connected=True,
            synced=gh_synced,
            last_synced_at=github_last_synced_at,
            coverage_start=gh_start,
            coverage_end=gh_end,
            history_complete=gh_complete,
            limitation=gh_note,
        )

    if not leetcode_connected:
        lc_coverage = ProviderCoverageItem(
            connected=False,
            synced=False,
            history_complete=False,
            limitation="LeetCode account is not connected.",
        )
    else:
        lc_min_dt, lc_max_dt = leetcode_bounds
        lc_synced = leetcode_last_synced_at is not None
        lc_start = (
            to_developer_local_date(lc_min_dt, developer_timezone)
            if lc_min_dt is not None
            else None
        )
        lc_end = (
            to_developer_local_date(lc_max_dt, developer_timezone)
            if lc_max_dt is not None
            else None
        )
        lc_note = (
            "LeetCode recentSubmissionList exposes a bounded recent submission window "
            "(~20 records); historical submission coverage is incomplete."
            if lc_synced
            else "LeetCode account connected but not yet synchronized."
        )
        lc_coverage = ProviderCoverageItem(
            connected=True,
            synced=lc_synced,
            last_synced_at=leetcode_last_synced_at,
            coverage_start=lc_start,
            coverage_end=lc_end,
            history_complete=False,
            limitation=lc_note,
        )

    return ActivityCoverageSchema(github=gh_coverage, leetcode=lc_coverage)
