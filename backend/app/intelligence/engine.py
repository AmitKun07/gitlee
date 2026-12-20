from datetime import UTC, date, datetime
from typing import Any

from app.intelligence.analyzers import (
    BalanceSignals,
    ConsistencySignals,
    GitHubSignals,
    LeetCodeSignals,
    analyze_consistency,
    analyze_github,
    analyze_leetcode,
    analyze_period_trends,
    analyze_platform_balance,
)
from app.intelligence.rules import (
    evaluate_consistency_rules,
    evaluate_github_and_trend_rules,
    evaluate_problem_solving_rules,
)
from app.intelligence.schemas import (
    DevelopmentDimension,
    DevelopmentProfileResponse,
    DimensionStatus,
    InsightItem,
    InsightPriority,
    IntelligenceReportResponse,
    TrendComparisonItem,
)
from app.schemas.analytics import AnalyticsOverviewResponse
from app.schemas.common import DailyActivityRecord

_PRIORITY_RANK: dict[InsightPriority, int] = {
    "high": 0,
    "medium": 1,
    "low": 2,
}


class IntelligenceEngine:
    """Deterministic, rule-based developer intelligence engine grounded in verified data."""

    @staticmethod
    def prioritize_insights(insights: list[InsightItem]) -> list[InsightItem]:
        """Deduplicate by rule ID and sort deterministically by priority then category."""
        seen: dict[str, InsightItem] = {}
        for item in insights:
            seen.setdefault(item.id, item)
        sentiment_rank = {"improvement": 0, "strength": 1, "observation": 2}
        return sorted(
            seen.values(),
            key=lambda item: (
                _PRIORITY_RANK[item.priority],
                sentiment_rank[item.sentiment],
                item.category,
                item.id,
            ),
        )

    @staticmethod
    def _collect_limitations(overview: AnalyticsOverviewResponse) -> list[str]:
        notes: list[str] = []
        for item in overview.data_availability:
            if item.limitation and item.status in ("partial", "unavailable", "not_connected"):
                msg = f"{item.domain}: {item.limitation}"
                if msg not in notes:
                    notes.append(msg)
        return notes

    @staticmethod
    def _build_dimensions(
        *,
        overview: AnalyticsOverviewResponse,
        consistency: ConsistencySignals,
        github: GitHubSignals,
        leetcode: LeetCodeSignals,
        balance: BalanceSignals,
    ) -> list[DevelopmentDimension]:
        # 1. Consistency dimension
        cons_dim_status: DimensionStatus = (
            "unavailable"
            if consistency.observed_days == 0 or consistency.active_day_ratio is None
            else ("available" if consistency.observed_days >= 14 else "partial")
        )
        ratio_display = (
            f"{round(consistency.active_day_ratio * 100.0, 1)}%"
            if consistency.active_day_ratio is not None
            else "unavailable"
        )
        cons_summary = (
            f"Active on {consistency.active_days} of {consistency.observed_days} observed days "
            f"({ratio_display}); current streak {consistency.current_streak}d."
            if consistency.observed_days > 0
            else "Insufficient synchronized coverage to evaluate daily consistency."
        )

        # 2. GitHub engineering dimension
        if not github.connected:
            gh_status: DimensionStatus = "not_connected"
            gh_summary = "No GitHub profile linked."
        elif not github.contributions_available and github.recent_events_count == 0:
            gh_status = "unavailable"
            gh_summary = "GitHub linked, but contributions and events have not synced yet."
        elif not github.contributions_available:
            gh_status = "partial"
            gh_summary = (
                f"{github.recent_events_count} recent public events observed; "
                "contribution calendar totals require GITHUB_TOKEN sync."
            )
        else:
            gh_status = "available"
            gh_summary = (
                f"{github.total_contributions or 0} contributions across "
                f"{github.active_contribution_days or 0} days; "
                f"{github.recent_events_count} recent public events."
            )

        # 3. LeetCode problem-solving dimension
        if not leetcode.connected:
            lc_status: DimensionStatus = "not_connected"
            lc_summary = "No LeetCode profile linked."
        else:
            lc_status = "partial" if leetcode.recorded_submissions_in_range > 0 else "available"
            if overview.leetcode.last_synced_at is None:
                lc_status = "unavailable"
                lc_summary = "LeetCode linked, awaiting initial synchronization."
            else:
                lc_summary = (
                    f"{leetcode.total_solved} cumulative solved "
                    f"(E:{leetcode.easy_solved} / M:{leetcode.medium_solved} / "
                    f"H:{leetcode.hard_solved}); {leetcode.recorded_submissions_in_range} "
                    "submissions in period."
                )

        # 4. Cross-platform balance dimension
        if not github.connected and not leetcode.connected:
            bal_status: DimensionStatus = "not_connected"
            bal_summary = "Connect GitHub and/or LeetCode to inspect platform balance."
        elif github.connected and leetcode.connected:
            bal_status = "partial"
            bal_summary = (
                f"GitHub {balance.github_activity_share_pct or 0}% / "
                f"LeetCode {balance.leetcode_activity_share_pct or 0}% across "
                f"{balance.both_days} dual-active days."
                if overview.activity.total_recorded_contributions > 0
                else "Both accounts linked with zero recorded activity in this period."
            )
        else:
            bal_status = "partial"
            single_name = "GitHub" if github.connected else "LeetCode"
            bal_summary = f"Single-provider mode ({single_name} only)."

        return [
            DevelopmentDimension(
                key="consistency",
                label="Consistency & Cadence",
                status=cons_dim_status,
                summary=cons_summary,
                metrics={
                    "active_days": consistency.active_days,
                    "observed_coverage_days": consistency.observed_days,
                    "active_day_ratio": consistency.active_day_ratio,
                    "weekly_consistency_ratio": consistency.weekly_consistency_ratio,
                    "current_streak": consistency.current_streak,
                    "longest_streak": consistency.longest_streak,
                },
                caveat=(
                    "Calculated strictly within synchronized provider coverage."
                    if cons_dim_status != "unavailable"
                    else "Sync a provider to establish observed history."
                ),
            ),
            DevelopmentDimension(
                key="github_engineering",
                label="GitHub Activity",
                status=gh_status,
                summary=gh_summary,
                metrics={
                    "total_contributions": github.total_contributions,
                    "active_contribution_days": github.active_contribution_days,
                    "recent_public_events": github.recent_events_count,
                    "active_public_repos": github.active_repo_count,
                    "public_repos": overview.github.public_repos,
                },
                caveat=(
                    "Contribution calendar counts and public repository events are kept separate; "
                    "repo language breakdown is not persisted."
                ),
            ),
            DevelopmentDimension(
                key="problem_solving",
                label="LeetCode Problem Solving",
                status=lc_status,
                summary=lc_summary,
                metrics={
                    "total_solved": overview.leetcode.total_solved,
                    "easy_solved": overview.leetcode.easy_solved,
                    "medium_solved": overview.leetcode.medium_solved,
                    "hard_solved": overview.leetcode.hard_solved,
                    "recorded_submissions_in_range": leetcode.recorded_submissions_in_range,
                    "recorded_acceptance_rate": leetcode.recorded_acceptance_rate_in_range,
                },
                caveat=(
                    "Solved difficulty totals are cumulative at last sync; submission history "
                    "reflects bounded recentSubmissionList (~20 latest per sync)."
                ),
            ),
            DevelopmentDimension(
                key="platform_balance",
                label="Cross-Platform Balance",
                status=bal_status,
                summary=bal_summary,
                metrics={
                    "github_only_days": balance.github_only_days,
                    "leetcode_only_days": balance.leetcode_only_days,
                    "both_days": balance.both_days,
                    "github_share_pct": balance.github_activity_share_pct,
                    "leetcode_share_pct": balance.leetcode_activity_share_pct,
                },
                caveat=(
                    "GitHub contributions and LeetCode submissions measure distinct kinds "
                    "of engineering activity and are shown side-by-side without weighting."
                ),
            ),
        ]

    @staticmethod
    def _build_ai_ready_context(
        *,
        overview: AnalyticsOverviewResponse,
        dimensions: list[DevelopmentDimension],
        insights: list[InsightItem],
        trends: list[TrendComparisonItem],
        limitations: list[str],
    ) -> dict[str, Any]:
        """Build a compact, grounded JSON payload safe for downstream AI narration or MCP."""
        return {
            "schema_version": "1.0",
            "developer_slug": overview.developer.slug,
            "timezone": overview.developer.timezone,
            "period": {
                "from_date": overview.period.from_date.isoformat(),
                "to_date": overview.period.to_date.isoformat(),
                "days": overview.period.days,
            },
            "dimensions": {
                dim.key: {"status": dim.status, "metrics": dim.metrics}
                for dim in dimensions
            },
            "top_insights": [
                {
                    "id": item.id,
                    "category": item.category,
                    "sentiment": item.sentiment,
                    "priority": item.priority,
                    "title": item.title,
                    "evidence": item.evidence,
                }
                for item in insights[:8]
            ],
            "trend_comparisons": [t.model_dump(mode="json") for t in trends],
            "known_limitations": limitations,
            "scoring_policy": "No synthetic composite developer score is computed.",
        }

    def evaluate(
        self,
        *,
        overview: AnalyticsOverviewResponse,
        all_records: list[DailyActivityRecord],
        now_utc: datetime | None = None,
    ) -> tuple[IntelligenceReportResponse, DevelopmentProfileResponse]:
        """Run all analyzers and rule sets to generate insights + development profile."""
        ts = now_utc or datetime.now(UTC)

        consistency_signals = analyze_consistency(
            period=overview.period,
            activity=overview.activity,
            consistency=overview.consistency,
            weekday_distribution=overview.weekday_distribution,
        )
        github_signals = analyze_github(period=overview.period, github=overview.github)
        leetcode_signals = analyze_leetcode(period=overview.period, leetcode=overview.leetcode)
        balance_signals = analyze_platform_balance(
            period=overview.period,
            activity=overview.activity,
            github_connected=overview.github.connected,
            leetcode_connected=overview.leetcode.connected,
        )
        trend_comparisons, _prev_start, _prev_end = analyze_period_trends(
            period=overview.period,
            all_records=all_records,
            coverage=overview.coverage,
        )

        raw_insights: list[InsightItem] = []
        raw_insights.extend(evaluate_consistency_rules(consistency_signals))
        raw_insights.extend(evaluate_problem_solving_rules(leetcode_signals))
        raw_insights.extend(
            evaluate_github_and_trend_rules(
                github=github_signals,
                balance=balance_signals,
                trends=trend_comparisons,
            )
        )

        prioritized = self.prioritize_insights(raw_insights)
        limitations = self._collect_limitations(overview)
        dimensions = self._build_dimensions(
            overview=overview,
            consistency=consistency_signals,
            github=github_signals,
            leetcode=leetcode_signals,
            balance=balance_signals,
        )
        ai_context = self._build_ai_ready_context(
            overview=overview,
            dimensions=dimensions,
            insights=prioritized,
            trends=trend_comparisons,
            limitations=limitations,
        )

        strengths = [item for item in prioritized if item.sentiment == "strength"]
        improvements = [item for item in prioritized if item.sentiment == "improvement"]
        patterns = [
            item.description for item in prioritized if item.sentiment == "observation"
        ]

        report = IntelligenceReportResponse(
            developer=overview.developer,
            period=overview.period,
            coverage=overview.coverage,
            insights=prioritized,
            trend_comparisons=trend_comparisons,
            limitations=limitations,
            ai_ready_context=ai_context,
            generated_at=ts,
        )
        dev_profile = DevelopmentProfileResponse(
            developer=overview.developer,
            period=overview.period,
            coverage=overview.coverage,
            dimensions=dimensions,
            strengths=strengths,
            improvements=improvements,
            patterns=patterns,
            limitations=limitations,
            ai_ready_context=ai_context,
            generated_at=ts,
        )
        return report, dev_profile


def resolve_reference_period(
    from_date: date | None, to_date: date | None
) -> tuple[date | None, date | None]:
    """Pass-through helper for consistent date validation."""
    return from_date, to_date
