from datetime import date, timedelta

from app.schemas.activity import ActivityCoverageSchema
from app.schemas.comparison import (
    ComparisonMetric,
    ComparisonOutcome,
    ComparisonTimeSeriesPoint,
    MetricStatus,
)

COMPARISON_DISPARITY_DAYS = 30


def _round_numeric(value: float) -> int | float:
    rounded = round(value, 2)
    return int(rounded) if isinstance(value, int) else rounded


def compare_numeric_metric(
    *,
    metric: str,
    label: str,
    unit: str,
    developer_a_value: int | float | None,
    developer_b_value: int | float | None,
    status_a: MetricStatus,
    status_b: MetricStatus,
    higher_is_better: bool = True,
    explanation: str | None = None,
) -> ComparisonMetric:
    """Compare two numeric metrics fairly without treating missing values as zero.

    Combined metric status priority:
    - ``not_connected`` if either side is not connected
    - ``unavailable`` if either side is unavailable
    - ``insufficient_data`` if either side lacks sufficient data
    - ``partial`` if either side relies on partial/bounded history
    - ``available`` when both sides have complete available values
    """
    pair_statuses = (status_a, status_b)
    for blocker in ("not_connected", "unavailable", "insufficient_data"):
        if blocker in pair_statuses:
            return ComparisonMetric(
                metric=metric,
                label=label,
                developer_a_value=developer_a_value,
                developer_b_value=developer_b_value,
                difference=None,
                difference_percentage=None,
                unit=unit,
                status=blocker,
                outcome="not_comparable",
                higher_is_better=higher_is_better,
                explanation=(
                    explanation or f"Metric cannot be compared ({blocker.replace('_', ' ')})."
                ),
            )

    if developer_a_value is None or developer_b_value is None:
        return ComparisonMetric(
            metric=metric,
            label=label,
            developer_a_value=developer_a_value,
            developer_b_value=developer_b_value,
            difference=None,
            difference_percentage=None,
            unit=unit,
            status="unavailable",
            outcome="not_comparable",
            higher_is_better=higher_is_better,
            explanation=explanation or "Metric value missing for one or both developers.",
        )

    combined_status: MetricStatus = "partial" if "partial" in pair_statuses else "available"
    raw_diff = developer_a_value - developer_b_value
    diff: int | float = (
        raw_diff
        if isinstance(developer_a_value, int) and isinstance(developer_b_value, int)
        else round(float(raw_diff), 2)
    )

    pct: float | None = None
    pct_note = explanation
    if developer_b_value == 0:
        if pct_note is None and developer_a_value != 0:
            pct_note = "Percentage difference is undefined because developer B baseline is zero."
    else:
        pct = round((float(raw_diff) / abs(float(developer_b_value))) * 100.0, 2)

    if developer_a_value == developer_b_value:
        outcome: ComparisonOutcome = "tie"
    elif higher_is_better:
        outcome = "developer_a" if developer_a_value > developer_b_value else "developer_b"
    else:
        outcome = "developer_a" if developer_a_value < developer_b_value else "developer_b"

    return ComparisonMetric(
        metric=metric,
        label=label,
        developer_a_value=_round_numeric(developer_a_value),
        developer_b_value=_round_numeric(developer_b_value),
        difference=diff,
        difference_percentage=pct,
        unit=unit,
        status=combined_status,
        outcome=outcome,
        higher_is_better=higher_is_better,
        explanation=pct_note,
    )


def align_time_series(
    *,
    from_date: date,
    to_date: date,
    series_a: dict[date, int],
    series_b: dict[date, int],
    covered_a_start: date | None,
    covered_a_end: date | None,
    covered_b_start: date | None,
    covered_b_end: date | None,
    connected_a: bool,
    connected_b: bool,
) -> list[ComparisonTimeSeriesPoint]:
    """Align two date-indexed series across [from_date, to_date].

    Returns ``None`` on dates where a developer's provider is disconnected or the date falls
    outside observed coverage bounds (or when a point exists in neither series and no range
    coverage bounds apply), avoiding fabricated zero-activity history.
    """
    all_dates = sorted(set(series_a) | set(series_b))
    has_cov_a = connected_a and covered_a_start is not None and covered_a_end is not None
    has_cov_b = connected_b and covered_b_start is not None and covered_b_end is not None

    if not all_dates and not has_cov_a and not has_cov_b:
        return []

    points: list[ComparisonTimeSeriesPoint] = []
    cursor = from_date
    while cursor <= to_date:
        val_a: int | None
        if not connected_a:
            val_a = None
        elif cursor in series_a:
            val_a = series_a[cursor]
        elif has_cov_a and covered_a_start <= cursor <= covered_a_end:  # type: ignore[operator]
            val_a = 0
        else:
            val_a = None

        val_b: int | None
        if not connected_b:
            val_b = None
        elif cursor in series_b:
            val_b = series_b[cursor]
        elif has_cov_b and covered_b_start <= cursor <= covered_b_end:  # type: ignore[operator]
            val_b = 0
        else:
            val_b = None

        if val_a is not None or val_b is not None:
            points.append(
                ComparisonTimeSeriesPoint(
                    date=cursor,
                    developer_a=val_a,
                    developer_b=val_b,
                )
            )
        cursor += timedelta(days=1)

    return points


def _coverage_span_days(start: date | None, end: date | None) -> int:
    if start is None or end is None or end < start:
        return 0
    return (end - start).days + 1


def detect_coverage_warnings(
    *,
    slug_a: str,
    slug_b: str,
    tz_a: str,
    tz_b: str,
    cov_a: ActivityCoverageSchema,
    cov_b: ActivityCoverageSchema,
) -> tuple[bool, str, list[str]]:
    """Build deterministic fairness and coverage warnings for comparing two profiles."""
    warnings: list[str] = []
    timezones_differ = tz_a != tz_b
    tz_note = (
        f"Each developer's daily activity is evaluated in their own configured timezone "
        f"({slug_a}: {tz_a}, {slug_b}: {tz_b}) and aligned by local calendar date."
        if timezones_differ
        else f"Both developers use timezone {tz_a}."
    )
    if timezones_differ:
        warnings.append(
            f"Timezones differ ({slug_a}: {tz_a}, {slug_b}: {tz_b}); local calendar day "
            "boundaries may shift identical UTC timestamps across adjacent dates."
        )

    # GitHub coverage fairness checks
    if cov_a.github.connected != cov_b.github.connected:
        warnings.append("Only one developer has a connected GitHub account.")
    elif cov_a.github.connected and cov_b.github.connected:
        if bool(cov_a.github.history_complete) != bool(cov_b.github.history_complete):
            warnings.append(
                "GitHub contribution calendar completeness differs between developers "
                "(ensure GITHUB_TOKEN is configured and both accounts are synced)."
            )
        span_a = _coverage_span_days(cov_a.github.coverage_start, cov_a.github.coverage_end)
        span_b = _coverage_span_days(cov_b.github.coverage_start, cov_b.github.coverage_end)
        if abs(span_a - span_b) > COMPARISON_DISPARITY_DAYS:
            warnings.append(
                f"Persisted GitHub history spans differ significantly "
                f"({slug_a}: {span_a} days vs {slug_b}: {span_b} days)."
            )

    # LeetCode coverage fairness checks
    if cov_a.leetcode.connected != cov_b.leetcode.connected:
        warnings.append("Only one developer has a connected LeetCode account.")
    elif cov_a.leetcode.connected and cov_b.leetcode.connected:
        warnings.append(
            "LeetCode submission history comes from recentSubmissionList (~20 most recent items "
            "per sync); submission counts and submission active days reflect bounded observations, "
            "whereas solved totals come from profile statistics."
        )
        span_a = _coverage_span_days(cov_a.leetcode.coverage_start, cov_a.leetcode.coverage_end)
        span_b = _coverage_span_days(cov_b.leetcode.coverage_start, cov_b.leetcode.coverage_end)
        if abs(span_a - span_b) > COMPARISON_DISPARITY_DAYS:
            warnings.append(
                f"Persisted LeetCode submission windows differ significantly "
                f"({slug_a}: {span_a} days vs {slug_b}: {span_b} days)."
            )

    return timezones_differ, tz_note, warnings
