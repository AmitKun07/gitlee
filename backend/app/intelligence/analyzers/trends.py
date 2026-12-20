from datetime import date, timedelta

from app.core.analytics_metrics import resolve_observed_coverage_bounds
from app.intelligence.schemas import TrendComparisonItem, TrendDirection
from app.schemas.activity import ActivityCoverageSchema
from app.schemas.analytics import AnalyticsPeriod
from app.schemas.common import DailyActivityRecord


def _compare_window_totals(
    *,
    metric: str,
    label: str,
    current_val: int | None,
    previous_val: int | None,
    current_cov_days: int,
    previous_cov_days: int,
    note: str | None = None,
) -> TrendComparisonItem:
    if (
        current_cov_days == 0
        or previous_cov_days == 0
        or current_val is None
        or previous_val is None
    ):
        return TrendComparisonItem(
            metric=metric,
            label=label,
            current_value=current_val,
            previous_value=previous_val,
            delta=None,
            percentage_change=None,
            direction="insufficient_data",
            current_covered_days=current_cov_days,
            previous_covered_days=previous_cov_days,
            comparable=False,
            note=note
            or "Prior window lacks observed provider coverage for a fair period comparison.",
        )

    delta = current_val - previous_val
    pct_change: float | None = None
    if previous_val > 0:
        pct_change = round((delta / previous_val) * 100.0, 2)
    elif current_val == 0:
        pct_change = 0.0

    direction: TrendDirection
    if delta == 0 or (previous_val > 0 and abs(delta / previous_val) < 0.05):
        direction = "stable"
    elif delta > 0:
        direction = "up"
    else:
        direction = "down"

    return TrendComparisonItem(
        metric=metric,
        label=label,
        current_value=current_val,
        previous_value=previous_val,
        delta=delta,
        percentage_change=pct_change,
        direction=direction,
        current_covered_days=current_cov_days,
        previous_covered_days=previous_cov_days,
        comparable=True,
        note=note,
    )


def _cov_days(start: date | None, end: date | None, win_start: date, win_end: date) -> int:
    if start is None or end is None:
        return 0
    s = max(start, win_start)
    e = min(end, win_end)
    return max((e - s).days + 1, 0) if s <= e else 0


def analyze_period_trends(
    *,
    period: AnalyticsPeriod,
    all_records: list[DailyActivityRecord],
    coverage: ActivityCoverageSchema,
) -> tuple[list[TrendComparisonItem], date, date]:
    """Compare current [from_date, to_date] against preceding equal-length window."""
    span_days = period.days
    prev_end = period.from_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span_days - 1)

    cur_rows = [r for r in all_records if period.from_date <= r.activity_date <= period.to_date]
    prev_rows = [r for r in all_records if prev_start <= r.activity_date <= prev_end]

    cur_obs = resolve_observed_coverage_bounds(coverage, period.from_date, period.to_date)
    prev_obs = resolve_observed_coverage_bounds(coverage, prev_start, prev_end)
    cur_cov_days = (cur_obs[1] - cur_obs[0]).days + 1 if cur_obs else 0
    prev_cov_days = (prev_obs[1] - prev_obs[0]).days + 1 if prev_obs else 0

    cur_total = sum(r.total_activity for r in cur_rows) if cur_cov_days > 0 else None
    prev_total = sum(r.total_activity for r in prev_rows) if prev_cov_days > 0 else None

    cur_active = (
        sum(1 for r in cur_rows if r.total_activity > 0) if cur_cov_days > 0 else None
    )
    prev_active = (
        sum(1 for r in prev_rows if r.total_activity > 0) if prev_cov_days > 0 else None
    )

    items = [
        _compare_window_totals(
            metric="total_recorded_activity",
            label="Total Recorded Activity",
            current_val=cur_total,
            previous_val=prev_total,
            current_cov_days=cur_cov_days,
            previous_cov_days=prev_cov_days,
        ),
        _compare_window_totals(
            metric="active_days",
            label="Active Days",
            current_val=cur_active,
            previous_val=prev_active,
            current_cov_days=cur_cov_days,
            previous_cov_days=prev_cov_days,
        ),
    ]

    gh_cov = coverage.github
    if gh_cov.connected and gh_cov.synced and gh_cov.coverage_start and gh_cov.coverage_end:
        gh_cur_days = _cov_days(
            gh_cov.coverage_start, gh_cov.coverage_end, period.from_date, period.to_date
        )
        gh_prev_days = _cov_days(gh_cov.coverage_start, gh_cov.coverage_end, prev_start, prev_end)
        items.append(
            _compare_window_totals(
                metric="github_contributions",
                label="GitHub Contributions",
                current_val=sum(r.github_count for r in cur_rows) if gh_cur_days > 0 else None,
                previous_val=sum(r.github_count for r in prev_rows) if gh_prev_days > 0 else None,
                current_cov_days=gh_cur_days,
                previous_cov_days=gh_prev_days,
            )
        )

    lc_cov = coverage.leetcode
    if lc_cov.connected and lc_cov.synced and lc_cov.coverage_start and lc_cov.coverage_end:
        lc_cur_days = _cov_days(
            lc_cov.coverage_start, lc_cov.coverage_end, period.from_date, period.to_date
        )
        lc_prev_days = _cov_days(lc_cov.coverage_start, lc_cov.coverage_end, prev_start, prev_end)
        items.append(
            _compare_window_totals(
                metric="leetcode_submissions",
                label="LeetCode Recorded Submissions",
                current_val=sum(r.leetcode_count for r in cur_rows) if lc_cur_days > 0 else None,
                previous_val=sum(r.leetcode_count for r in prev_rows) if lc_prev_days > 0 else None,
                current_cov_days=lc_cur_days,
                previous_cov_days=lc_prev_days,
                note=(
                    "Based on persisted recentSubmissionList records; prior window may "
                    "reflect bounded provider history."
                ),
            )
        )

    return items, prev_start, prev_end
