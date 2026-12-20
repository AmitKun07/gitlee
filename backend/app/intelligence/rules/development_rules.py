from app.intelligence.analyzers.balance import BalanceSignals
from app.intelligence.analyzers.github import GitHubSignals
from app.intelligence.schemas import InsightItem, TrendComparisonItem


def evaluate_github_and_trend_rules(
    *,
    github: GitHubSignals,
    balance: BalanceSignals,
    trends: list[TrendComparisonItem],
) -> list[InsightItem]:
    """Generate factual GitHub, period-trend, and cross-platform balance insights."""
    insights: list[InsightItem] = []

    # 1. GitHub activity rules
    if not github.connected:
        insights.append(
            InsightItem(
                id="github.not_connected",
                title="GitHub account not linked",
                category="github_activity",
                sentiment="observation",
                priority="medium",
                description=(
                    "Link a GitHub username to track contribution calendars and "
                    "public repository activity alongside LeetCode."
                ),
                evidence={"github_connected": False},
                period=github.period_label,
                data_quality="high",
                recommended_action="Connect your GitHub handle from the Profile page.",
            )
        )
    elif not github.contributions_available:
        insights.append(
            InsightItem(
                id="github.contributions.unavailable",
                title="GitHub contribution calendar unavailable",
                category="github_activity",
                sentiment="observation",
                priority="high",
                description=(
                    "GitHub profile is connected, but daily contribution calendar counts "
                    "are not persisted yet (sync with GITHUB_TOKEN required)."
                ),
                evidence={
                    "contributions_available": False,
                    "recent_events_count": github.recent_events_count,
                },
                period=github.period_label,
                data_quality="limited",
                recommended_action=(
                    "Configure GITHUB_TOKEN and run a GitHub sync to populate "
                    "contribution calendar totals."
                ),
            )
        )
    elif github.total_contributions is not None and github.total_contributions > 0:
        avg_gh = github.average_daily_contributions or 0
        insights.append(
            InsightItem(
                id="github.contributions.summary",
                title=f"{github.total_contributions} GitHub contributions recorded",
                category="github_activity",
                sentiment="strength" if avg_gh >= 2.0 else "observation",
                priority="medium",
                description=(
                    f"Persisted GitHub GraphQL calendar recorded "
                    f"{github.total_contributions} contributions across "
                    f"{github.active_contribution_days or 0} active days."
                ),
                evidence={
                    "total_contributions": github.total_contributions,
                    "active_contribution_days": github.active_contribution_days,
                    "average_daily_contributions": github.average_daily_contributions,
                },
                period=github.period_label,
                data_quality="high",
            )
        )

    if github.connected and github.recent_events_count > 0 and github.top_repo_name:
        insights.append(
            InsightItem(
                id="github.events.focus",
                title=f"Most active public repository: {github.top_repo_name}",
                category="github_activity",
                sentiment="observation",
                priority="low",
                description=(
                    f"{github.top_repo_name} accounted for {github.top_repo_events} of "
                    f"{github.recent_events_count} recent public GitHub events across "
                    f"{github.active_repo_count} repositories."
                ),
                evidence={
                    "top_repo": github.top_repo_name,
                    "top_repo_events": github.top_repo_events,
                    "recent_events_count": github.recent_events_count,
                    "top_event_type": github.top_event_type,
                },
                period=github.period_label,
                data_quality="partial",
                confidence_note=(
                    "Based on GitHub recent public events stream; kept separate "
                    "from full contribution calendar counts."
                ),
            )
        )

    # 2. Period-over-period trend rules
    total_trend = next(
        (t for t in trends if t.metric == "total_recorded_activity" and t.comparable),
        None,
    )
    if total_trend is not None and total_trend.percentage_change is not None:
        if total_trend.direction == "up" and total_trend.percentage_change >= 15.0:
            insights.append(
                InsightItem(
                    id="trend.activity.increasing",
                    title=f"Activity rose {total_trend.percentage_change}% vs prior period",
                    category="development_trend",
                    sentiment="strength",
                    priority="high",
                    description=(
                        f"Total recorded activity increased from {total_trend.previous_value} "
                        f"to {total_trend.current_value} compared with the preceding "
                        f"{total_trend.previous_covered_days}-day covered window."
                    ),
                    evidence={
                        "current_value": total_trend.current_value,
                        "previous_value": total_trend.previous_value,
                        "percentage_change": total_trend.percentage_change,
                    },
                    period=balance.period_label,
                    data_quality="high",
                )
            )
        elif total_trend.direction == "down" and total_trend.percentage_change <= -20.0:
            insights.append(
                InsightItem(
                    id="trend.activity.declining",
                    title=(
                        f"Activity declined {abs(total_trend.percentage_change)}% vs prior period"
                    ),
                    category="development_trend",
                    sentiment="improvement",
                    priority="high",
                    description=(
                        f"Total recorded activity dropped from {total_trend.previous_value} "
                        f"to {total_trend.current_value} relative to the preceding period."
                    ),
                    evidence={
                        "current_value": total_trend.current_value,
                        "previous_value": total_trend.previous_value,
                        "percentage_change": total_trend.percentage_change,
                    },
                    period=balance.period_label,
                    data_quality="high",
                    recommended_action=(
                        "Check whether recent focus shifted offline or re-establish a "
                        "lightweight weekly check-in target."
                    ),
                )
            )

    # 3. Cross-platform balance rules
    if balance.mode == "both_balanced":
        insights.append(
            InsightItem(
                id="balance.dual_platform.healthy",
                title="Balanced GitHub and LeetCode activity",
                category="platform_balance",
                sentiment="strength",
                priority="medium",
                description=(
                    f"Maintained activity across both platforms ({balance.both_days} overlap days; "
                    f"GitHub {balance.github_activity_share_pct}% / "
                    f"LeetCode {balance.leetcode_activity_share_pct}%)."
                ),
                evidence={
                    "both_days": balance.both_days,
                    "github_share_pct": balance.github_activity_share_pct,
                    "leetcode_share_pct": balance.leetcode_activity_share_pct,
                },
                period=balance.period_label,
                data_quality="partial",
            )
        )
    elif balance.mode == "github_dominant" and balance.leetcode_connected:
        insights.append(
            InsightItem(
                id="balance.github_dominant",
                title="Activity strongly concentrated on GitHub",
                category="platform_balance",
                sentiment="observation",
                priority="medium",
                description=(
                    f"GitHub accounted for {balance.github_activity_share_pct}% of recorded "
                    f"activity ({balance.github_only_days} GitHub-only days vs "
                    f"{balance.leetcode_only_days} LeetCode-only days)."
                ),
                evidence={
                    "github_share_pct": balance.github_activity_share_pct,
                    "github_only_days": balance.github_only_days,
                    "leetcode_only_days": balance.leetcode_only_days,
                    "both_days": balance.both_days,
                },
                period=balance.period_label,
                data_quality="partial",
                recommended_action=(
                    "If practicing algorithms, add 1-2 short LeetCode sessions per week "
                    "alongside regular repository work."
                ),
            )
        )
    elif balance.mode == "leetcode_dominant" and balance.github_connected:
        insights.append(
            InsightItem(
                id="balance.leetcode_dominant",
                title="Activity heavily concentrated on LeetCode",
                category="platform_balance",
                sentiment="observation",
                priority="medium",
                description=(
                    f"LeetCode submissions accounted for {balance.leetcode_activity_share_pct}% "
                    f"of recorded activity in this window."
                ),
                evidence={
                    "leetcode_share_pct": balance.leetcode_activity_share_pct,
                    "leetcode_only_days": balance.leetcode_only_days,
                    "github_only_days": balance.github_only_days,
                },
                period=balance.period_label,
                data_quality="partial",
                recommended_action=(
                    "Pair algorithmic practice with small repository commits or project "
                    "builds to keep GitHub development active."
                ),
            )
        )

    return insights
