from dataclasses import dataclass

from app.schemas.analytics import (
    AnalyticsPeriod,
    ConsistencyMetrics,
    DevelopmentActivityMetrics,
    WeekdayDistributionItem,
)


@dataclass(frozen=True, slots=True)
class ConsistencySignals:
    """Interpreted consistency facts derived strictly within observed coverage."""

    period_label: str
    observed_days: int
    active_days: int
    active_day_ratio: float | None
    weekly_consistency_ratio: float | None
    consecutive_active_weeks: int
    current_streak: int
    longest_streak: int
    longest_gap_days: int | None
    weekday_activity_total: int
    weekend_activity_total: int
    top_weekday_label: str | None
    top_weekday_total: int


def analyze_consistency(
    *,
    period: AnalyticsPeriod,
    activity: DevelopmentActivityMetrics,
    consistency: ConsistencyMetrics,
    weekday_distribution: list[WeekdayDistributionItem],
) -> ConsistencySignals:
    """Extract deterministic consistency patterns without assuming unknown history is inactive."""
    period_label = f"{period.from_date.isoformat()} to {period.to_date.isoformat()}"
    weekday_total = sum(item.total_activity for item in weekday_distribution if item.weekday < 5)
    weekend_total = sum(item.total_activity for item in weekday_distribution if item.weekday >= 5)

    top_day = max(weekday_distribution, key=lambda item: item.total_activity, default=None)
    top_label = top_day.label if top_day and top_day.total_activity > 0 else None
    top_total = top_day.total_activity if top_day and top_day.total_activity > 0 else 0

    return ConsistencySignals(
        period_label=period_label,
        observed_days=consistency.observed_coverage_days,
        active_days=activity.active_days,
        active_day_ratio=consistency.active_day_ratio,
        weekly_consistency_ratio=consistency.weekly_consistency_ratio,
        consecutive_active_weeks=consistency.consecutive_active_weeks,
        current_streak=consistency.current_streak,
        longest_streak=consistency.longest_streak,
        longest_gap_days=consistency.longest_inactivity_gap_days,
        weekday_activity_total=weekday_total,
        weekend_activity_total=weekend_total,
        top_weekday_label=top_label,
        top_weekday_total=top_total,
    )
