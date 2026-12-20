from app.intelligence.analyzers.leetcode import LeetCodeSignals
from app.intelligence.schemas import InsightItem


def evaluate_problem_solving_rules(signals: LeetCodeSignals) -> list[InsightItem]:
    """Generate explainable LeetCode difficulty progression and submission insights."""
    insights: list[InsightItem] = []

    if not signals.connected:
        insights.append(
            InsightItem(
                id="leetcode.not_connected",
                title="LeetCode account not linked",
                category="leetcode_activity",
                sentiment="observation",
                priority="medium",
                description=(
                    "Connect a LeetCode username to track problem-solving difficulty balance "
                    "and recent submission patterns."
                ),
                evidence={"leetcode_connected": False},
                period=signals.period_label,
                data_quality="high",
                recommended_action="Connect your LeetCode username from the Profile page.",
            )
        )
        return insights

    if signals.total_solved > 0 and signals.medium_plus_hard_share_pct is not None:
        if signals.medium_plus_hard_share_pct >= 55.0:
            insights.append(
                InsightItem(
                    id="problem_solving.difficulty.advanced_mix",
                    title="Strong Medium and Hard problem progression",
                    category="problem_solving",
                    sentiment="strength",
                    priority="medium",
                    description=(
                        f"Medium and Hard problems account for "
                        f"{signals.medium_plus_hard_share_pct}% of solved problems "
                        f"({signals.medium_solved} Medium, {signals.hard_solved} Hard)."
                    ),
                    evidence={
                        "total_solved": signals.total_solved,
                        "easy_solved": signals.easy_solved,
                        "medium_solved": signals.medium_solved,
                        "hard_solved": signals.hard_solved,
                        "medium_plus_hard_share_pct": signals.medium_plus_hard_share_pct,
                    },
                    period="Cumulative at last sync",
                    data_quality="high",
                )
            )
        elif (
            signals.total_solved >= 30
            and signals.easy_share_pct is not None
            and signals.easy_share_pct >= 70.0
        ):
            insights.append(
                InsightItem(
                    id="problem_solving.difficulty.easy_heavy",
                    title="Opportunity to step up to Medium problems",
                    category="improvement",
                    sentiment="improvement",
                    priority="medium",
                    description=(
                        f"{signals.easy_share_pct}% of {signals.total_solved} solved "
                        f"problems are Easy ({signals.easy_solved} Easy, "
                        f"{signals.medium_solved} Medium, {signals.hard_solved} Hard)."
                    ),
                    evidence={
                        "total_solved": signals.total_solved,
                        "easy_solved": signals.easy_solved,
                        "medium_solved": signals.medium_solved,
                        "hard_solved": signals.hard_solved,
                        "easy_share_pct": signals.easy_share_pct,
                    },
                    period="Cumulative at last sync",
                    data_quality="high",
                    recommended_action=(
                        "Mix 1-2 Medium problems per week on core data structures to "
                        "broaden difficulty coverage."
                    ),
                )
            )

    if signals.recorded_submissions_in_range > 0:
        acc_rate = signals.recorded_acceptance_rate_in_range
        lang_suffix = (
            f" Primary language in recent submissions: {signals.top_recent_language} "
            f"({signals.top_recent_language_pct}%)."
            if signals.top_recent_language
            else ""
        )
        insights.append(
            InsightItem(
                id="leetcode.submissions.recent_summary",
                title=(
                    f"{signals.recorded_submissions_in_range} recorded LeetCode submissions"
                ),
                category="leetcode_activity",
                sentiment="observation",
                priority="low",
                description=(
                    f"Recorded {signals.recorded_submissions_in_range} submissions in period"
                    + (f" ({acc_rate}% accepted)." if acc_rate is not None else ".")
                    + lang_suffix
                ),
                evidence={
                    "recorded_submissions_in_range": signals.recorded_submissions_in_range,
                    "recorded_acceptance_rate_in_range": acc_rate,
                    "top_recent_language": signals.top_recent_language,
                },
                period=signals.period_label,
                data_quality="partial",
                confidence_note=(
                    "Bounded by LeetCode recentSubmissionList (~20 latest items per sync); "
                    "does not represent complete historical submissions."
                ),
            )
        )
    elif signals.total_solved > 0:
        insights.append(
            InsightItem(
                id="leetcode.submissions.none_in_window",
                title="No recent LeetCode submissions in selected window",
                category="leetcode_activity",
                sentiment="observation",
                priority="low",
                description=(
                    f"Cumulative solved total is {signals.total_solved}, with zero "
                    f"persisted submissions falling inside {signals.period_label}."
                ),
                evidence={
                    "total_solved": signals.total_solved,
                    "recorded_submissions_in_range": 0,
                },
                period=signals.period_label,
                data_quality="partial",
                confidence_note=(
                    "Older submissions beyond LeetCode's recentSubmissionList window "
                    "may not be visible."
                ),
            )
        )

    return insights
