from app.intelligence.analyzers.consistency import ConsistencySignals
from app.intelligence.schemas import DataQualityLevel, InsightItem


def evaluate_consistency_rules(signals: ConsistencySignals) -> list[InsightItem]:
    """Generate explainable consistency strengths and cadence improvement insights."""
    insights: list[InsightItem] = []

    if signals.observed_days == 0 or signals.active_day_ratio is None:
        return [
            InsightItem(
                id="consistency.coverage.insufficient",
                title="Synchronization needed for consistency analysis",
                category="consistency",
                sentiment="observation",
                priority="medium",
                description=(
                    "No synchronized provider coverage intersects this period, so "
                    "consistency ratios and inactivity gaps are withheld."
                ),
                evidence={"observed_coverage_days": signals.observed_days},
                period=signals.period_label,
                data_quality="limited",
                recommended_action=(
                    "Sync a linked GitHub or LeetCode account to establish observed history."
                ),
            )
        ]

    quality: DataQualityLevel = "high" if signals.observed_days >= 14 else "partial"
    ratio_pct = round(signals.active_day_ratio * 100.0, 1)

    if signals.observed_days >= 7 and signals.active_day_ratio >= 0.7:
        insights.append(
            InsightItem(
                id="consistency.active_ratio.strong",
                title="Strong daily coding cadence",
                category="consistency",
                sentiment="strength",
                priority="high",
                description=(
                    f"Recorded activity on {signals.active_days} of "
                    f"{signals.observed_days} observed days ({ratio_pct}% active)."
                ),
                evidence={
                    "active_days": signals.active_days,
                    "observed_coverage_days": signals.observed_days,
                    "active_day_ratio": signals.active_day_ratio,
                },
                period=signals.period_label,
                data_quality=quality,
            )
        )
    elif signals.observed_days >= 14 and signals.active_day_ratio < 0.25:
        insights.append(
            InsightItem(
                id="consistency.active_ratio.low",
                title="Room to build a steadier daily habit",
                category="improvement",
                sentiment="improvement",
                priority="high",
                description=(
                    f"Activity was recorded on {ratio_pct}% of observed days "
                    f"({signals.active_days}/{signals.observed_days} days)."
                ),
                evidence={
                    "active_days": signals.active_days,
                    "observed_coverage_days": signals.observed_days,
                    "active_day_ratio": signals.active_day_ratio,
                },
                period=signals.period_label,
                data_quality=quality,
                recommended_action=(
                    "Aim for short, regular sessions 3-4 days per week rather than "
                    "concentrating work into occasional bursts."
                ),
            )
        )

    if signals.weekly_consistency_ratio is not None and signals.observed_days >= 21:
        wk_pct = round(signals.weekly_consistency_ratio * 100.0, 1)
        if signals.weekly_consistency_ratio >= 0.85:
            insights.append(
                InsightItem(
                    id="consistency.weekly.steady",
                    title="Consistent week-over-week participation",
                    category="consistency",
                    sentiment="strength",
                    priority="medium",
                    description=(
                        f"Active in {wk_pct}% of observed weeks, with "
                        f"{signals.consecutive_active_weeks} consecutive active weeks."
                    ),
                    evidence={
                        "weekly_consistency_ratio": signals.weekly_consistency_ratio,
                        "consecutive_active_weeks": signals.consecutive_active_weeks,
                    },
                    period=signals.period_label,
                    data_quality=quality,
                )
            )

    if signals.current_streak >= 7:
        insights.append(
            InsightItem(
                id="consistency.streak.active",
                title=f"Active {signals.current_streak}-day streak",
                category="consistency",
                sentiment="strength",
                priority="high" if signals.current_streak >= 14 else "medium",
                description=(
                    f"Currently on a {signals.current_streak}-day streak "
                    f"(longest observed: {signals.longest_streak} days)."
                ),
                evidence={
                    "current_streak": signals.current_streak,
                    "longest_streak": signals.longest_streak,
                },
                period=signals.period_label,
                data_quality=quality,
            )
        )

    if signals.longest_gap_days is not None and signals.longest_gap_days >= 7:
        insights.append(
            InsightItem(
                id="consistency.gap.notable",
                title="Extended inactivity gap inside observed history",
                category="consistency",
                sentiment="observation",
                priority="medium",
                description=(
                    f"Longest break within synced coverage lasted "
                    f"{signals.longest_gap_days} consecutive days."
                ),
                evidence={"longest_inactivity_gap_days": signals.longest_gap_days},
                period=signals.period_label,
                data_quality=quality,
                recommended_action=(
                    "Review whether lighter review commits or single-problem check-ins "
                    "help bridge multi-day breaks."
                ),
            )
        )

    total_weekly = signals.weekday_activity_total + signals.weekend_activity_total
    if total_weekly > 0 and signals.top_weekday_label is not None:
        weekend_share = round((signals.weekend_activity_total / total_weekly) * 100.0, 1)
        insights.append(
            InsightItem(
                id="consistency.schedule.pattern",
                title=f"Peak coding day: {signals.top_weekday_label}",
                category="consistency",
                sentiment="observation",
                priority="low",
                description=(
                    f"{signals.top_weekday_label} recorded the highest volume "
                    f"({signals.top_weekday_total} events); weekend activity represents "
                    f"{weekend_share}% of the period."
                ),
                evidence={
                    "top_weekday": signals.top_weekday_label,
                    "top_weekday_total": signals.top_weekday_total,
                    "weekend_share_pct": weekend_share,
                },
                period=signals.period_label,
                data_quality=quality,
            )
        )

    return insights
