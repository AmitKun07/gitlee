from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from app.models.goals import DeveloperGoal
from app.repositories.analytics import AnalyticsRepository
from app.repositories.exceptions import ProfileNotFoundError
from app.repositories.goals import GoalsRepository
from app.schemas.analytics import MAX_ANALYTICS_RANGE_DAYS, AnalyticsOverviewResponse
from app.schemas.goals import (
    AchievementItemResponse,
    CreateGoalRequest,
    GoalProgressResponse,
    GoalsAndProgressSummaryResponse,
    GoalStatus,
    ProgressNotificationItem,
    UpdateGoalRequest,
)
from app.services.analytics import AnalyticsService


@dataclass(frozen=True, slots=True)
class _AchievementSpec:
    code: str
    title: str
    description: str
    category: Literal["consistency", "leetcode", "github", "combined"]
    metric_name: str
    threshold: int


_ACHIEVEMENT_SPECS: tuple[_AchievementSpec, ...] = (
    _AchievementSpec(
        code="first_active_week",
        title="First Active Week",
        description="Recorded activity in at least one calendar week within observed coverage.",
        category="consistency",
        metric_name="active_weeks",
        threshold=1,
    ),
    _AchievementSpec(
        code="streak_7d",
        title="7-Day Consistency Streak",
        description="Maintained recorded development activity for 7 consecutive local days.",
        category="consistency",
        metric_name="longest_streak",
        threshold=7,
    ),
    _AchievementSpec(
        code="streak_30d",
        title="30-Day Consistency Streak",
        description="Maintained recorded development activity for 30 consecutive local days.",
        category="consistency",
        metric_name="longest_streak",
        threshold=30,
    ),
    _AchievementSpec(
        code="consistent_4_weeks",
        title="Four Consecutive Active Weeks",
        description="Sustained recorded activity across 4 consecutive Monday-Sunday weeks.",
        category="consistency",
        metric_name="max_consecutive_active_weeks",
        threshold=4,
    ),
    _AchievementSpec(
        code="lc_first_solved",
        title="First LeetCode Problem Solved",
        description="Reached at least 1 solved problem on linked LeetCode profile statistics.",
        category="leetcode",
        metric_name="leetcode_total_solved",
        threshold=1,
    ),
    _AchievementSpec(
        code="lc_solved_10",
        title="10 LeetCode Problems Solved",
        description="Reached at least 10 solved problems on linked LeetCode profile statistics.",
        category="leetcode",
        metric_name="leetcode_total_solved",
        threshold=10,
    ),
    _AchievementSpec(
        code="lc_solved_50",
        title="50 LeetCode Problems Solved",
        description="Reached at least 50 solved problems on linked LeetCode profile statistics.",
        category="leetcode",
        metric_name="leetcode_total_solved",
        threshold=50,
    ),
    _AchievementSpec(
        code="gh_first_contribution",
        title="First Recorded GitHub Contribution",
        description="Recorded at least 1 GitHub GraphQL calendar contribution.",
        category="github",
        metric_name="github_contributions",
        threshold=1,
    ),
    _AchievementSpec(
        code="gh_contributions_100",
        title="100 GitHub Contributions",
        description=(
            "Recorded at least 100 GitHub GraphQL calendar contributions in observed window."
        ),
        category="github",
        metric_name="github_contributions",
        threshold=100,
    ),
    _AchievementSpec(
        code="combined_first_day",
        title="Dual-Platform Synergy Day",
        description=(
            "Recorded both GitHub contributions and LeetCode submissions on the same local day."
        ),
        category="combined",
        metric_name="both_days",
        threshold=1,
    ),
    _AchievementSpec(
        code="combined_7_days",
        title="7 Dual-Platform Active Days",
        description="Recorded 7 local days with both GitHub and LeetCode activity.",
        category="combined",
        metric_name="both_days",
        threshold=7,
    ),
)


class GoalsService:
    """Evaluates developer goals & deterministic achievements strictly from persisted analytics."""

    def __init__(
        self,
        *,
        goals_repo: GoalsRepository,
        analytics_repo: AnalyticsRepository,
        analytics_service: AnalyticsService,
    ) -> None:
        self._goals_repo = goals_repo
        self._analytics_repo = analytics_repo
        self._analytics = analytics_service

    async def _require_developer(self, slug: str):
        profile = await self._analytics_repo.get_developer_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")
        return profile

    def _evaluate_goal(
        self,
        goal: DeveloperGoal,
        *,
        developer_slug: str,
        overview: AnalyticsOverviewResponse,
        today_local: date,
    ) -> GoalProgressResponse:
        gh_cov = overview.coverage.github
        lc_cov = overview.coverage.leetcode

        current_value = 0
        coverage_sufficient = False
        data_quality: Literal["complete", "partial", "unavailable"] = "unavailable"
        limitation: str | None = None

        gtype = goal.goal_type
        if gtype == "leetcode_problems_solved":
            if overview.leetcode.connected and overview.leetcode.total_solved is not None:
                current_value = overview.leetcode.total_solved
                coverage_sufficient = True
                data_quality = "complete"
            else:
                limitation = "Link and sync a LeetCode profile to measure total solved problems."
        elif gtype == "leetcode_accepted_submissions":
            if overview.leetcode.connected and lc_cov.synced:
                current_value = overview.leetcode.recorded_accepted_in_range
                coverage_sufficient = True
                data_quality = "partial"
                limitation = lc_cov.limitation
            else:
                limitation = "LeetCode recent submission history is not connected or synced."
        elif gtype == "github_contributions":
            if (
                overview.github.connected
                and overview.github.contributions_available
                and gh_cov.synced
            ):
                current_value = overview.activity.github_contributions
                coverage_sufficient = True
                data_quality = "complete"
            else:
                limitation = (
                    gh_cov.limitation
                    or "GitHub GraphQL contribution history is unavailable (requires GITHUB_TOKEN)."
                )
        elif gtype == "active_days":
            if gh_cov.synced or lc_cov.synced:
                current_value = overview.activity.active_days
                coverage_sufficient = True
                data_quality = "complete" if (gh_cov.synced and lc_cov.synced) else "partial"
                if not (gh_cov.synced and lc_cov.synced):
                    limitation = (
                        "Measured from synced provider(s) only; unsynced provider excluded."
                    )
            else:
                limitation = "No synced GitHub or LeetCode activity is available for this window."
        elif gtype == "weekly_activity":
            if gh_cov.synced or lc_cov.synced:
                # Evaluated via trends.weekly_trend inside _evaluate_goal_with_overview
                current_value = overview.activity.total_recorded_contributions
                coverage_sufficient = True
                data_quality = "partial"
                limitation = "Measured as total combined activity within goal window."
            else:
                limitation = "Connect and sync at least one provider to measure activity targets."
        elif gtype == "consistent_weeks":
            if gh_cov.synced or lc_cov.synced:
                current_value = overview.consistency.max_consecutive_active_weeks
                coverage_sufficient = True
                data_quality = "complete" if (gh_cov.synced and lc_cov.synced) else "partial"
            else:
                limitation = "Connect and sync at least one provider to evaluate weekly streaks."

        progress_pct = (
            min(100.0, round((current_value / goal.target_value) * 100.0, 1))
            if coverage_sufficient and goal.target_value > 0
            else 0.0
        )

        if not coverage_sufficient:
            status: GoalStatus = "insufficient_coverage"
        elif current_value >= goal.target_value:
            status = "completed"
        elif goal.end_date < today_local:
            status = "expired"
        else:
            status = "in_progress"

        days_left = (goal.end_date - today_local).days
        deadline_approaching = status == "in_progress" and 0 <= days_left <= 7

        return GoalProgressResponse(
            id=goal.id,
            developer_slug=developer_slug,
            goal_type=goal.goal_type,  # type: ignore[arg-type]
            title=goal.title,
            target_value=goal.target_value,
            current_value=current_value,
            progress_pct=progress_pct,
            start_date=goal.start_date,
            end_date=goal.end_date,
            status=status,
            coverage_sufficient=coverage_sufficient,
            data_quality=data_quality,
            limitation=limitation,
            deadline_approaching=deadline_approaching,
            created_at=goal.created_at,
            updated_at=goal.updated_at,
        )

    async def _evaluate_goal_with_overview(
        self, slug: str, goal: DeveloperGoal, today_local: date
    ) -> GoalProgressResponse:
        eval_end = (
            min(goal.end_date, today_local) if goal.start_date <= today_local else goal.end_date
        )
        if (eval_end - goal.start_date).days > MAX_ANALYTICS_RANGE_DAYS:
            eval_end = goal.end_date
        overview = await self._analytics.get_overview(
            slug,
            from_date=goal.start_date,
            to_date=eval_end,
        )
        if goal.goal_type == "weekly_activity":
            trends = await self._analytics.get_trends(
                slug, from_date=goal.start_date, to_date=eval_end
            )
            peak_week = max((w.total_activity for w in trends.weekly_trend), default=0)
            evaluated = self._evaluate_goal(
                goal, developer_slug=slug, overview=overview, today_local=today_local
            )
            if evaluated.coverage_sufficient:
                pct = min(100.0, round((peak_week / goal.target_value) * 100.0, 1))
                new_status: GoalStatus = (
                    "completed"
                    if peak_week >= goal.target_value
                    else ("expired" if goal.end_date < today_local else "in_progress")
                )
                return evaluated.model_copy(
                    update={
                        "current_value": peak_week,
                        "progress_pct": pct,
                        "status": new_status,
                        "limitation": (
                            "Peak Monday-Sunday weekly total activity inside goal window."
                        ),
                    }
                )
            return evaluated

        return self._evaluate_goal(
            goal, developer_slug=slug, overview=overview, today_local=today_local
        )

    async def list_goals(self, slug: str) -> list[GoalProgressResponse]:
        profile = await self._require_developer(slug)
        goals = await self._goals_repo.list_goals(profile.id)
        today_local = datetime.now(UTC).date()
        results: list[GoalProgressResponse] = []
        for goal in goals:
            results.append(await self._evaluate_goal_with_overview(profile.slug, goal, today_local))
        return results

    async def create_goal(self, slug: str, payload: CreateGoalRequest) -> GoalProgressResponse:
        profile = await self._require_developer(slug)
        goal = await self._goals_repo.create_goal(
            developer_profile_id=profile.id,
            goal_type=payload.goal_type,
            title=payload.title,
            target_value=payload.target_value,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
        today_local = datetime.now(UTC).date()
        return await self._evaluate_goal_with_overview(profile.slug, goal, today_local)

    async def update_goal(
        self, slug: str, goal_id: UUID, payload: UpdateGoalRequest
    ) -> GoalProgressResponse | None:
        profile = await self._require_developer(slug)
        goal = await self._goals_repo.get_goal(profile.id, goal_id)
        if goal is None:
            return None
        next_start = payload.start_date or goal.start_date
        next_end = payload.end_date or goal.end_date
        if next_start > next_end:
            raise ValueError("start_date must be on or before end_date")
        if (next_end - next_start).days > MAX_ANALYTICS_RANGE_DAYS:
            raise ValueError(f"Goal window must not exceed {MAX_ANALYTICS_RANGE_DAYS} days")

        if payload.title is not None:
            goal.title = payload.title
        if payload.target_value is not None:
            goal.target_value = payload.target_value
        goal.start_date = next_start
        goal.end_date = next_end

        today_local = datetime.now(UTC).date()
        return await self._evaluate_goal_with_overview(profile.slug, goal, today_local)

    async def delete_goal(self, slug: str, goal_id: UUID) -> bool:
        profile = await self._require_developer(slug)
        goal = await self._goals_repo.get_goal(profile.id, goal_id)
        if goal is None:
            return False
        await self._goals_repo.delete_goal(goal)
        return True

    async def evaluate_achievements(self, slug: str) -> list[AchievementItemResponse]:
        profile = await self._require_developer(slug)
        # Evaluate over trailing 365-day window via existing AnalyticsService
        today_utc = datetime.now(UTC).date()
        overview = await self._analytics.get_overview(
            profile.slug,
            from_date=date.fromordinal(max(1, today_utc.toordinal() - 365)),
            to_date=today_utc,
        )

        gh_cov = overview.coverage.github
        lc_cov = overview.coverage.leetcode
        any_synced = gh_cov.synced or lc_cov.synced

        metric_values: dict[str, tuple[int, str, str]] = {
            "active_weeks": (
                overview.consistency.active_weeks if any_synced else 0,
                "complete" if (gh_cov.synced and lc_cov.synced) else "partial",
                "Derived from persisted unified daily activities inside observed coverage.",
            ),
            "longest_streak": (
                overview.consistency.longest_streak if any_synced else 0,
                "complete" if (gh_cov.synced and lc_cov.synced) else "partial",
                "Consecutive local calendar days with recorded activity.",
            ),
            "max_consecutive_active_weeks": (
                overview.consistency.max_consecutive_active_weeks if any_synced else 0,
                "complete" if (gh_cov.synced and lc_cov.synced) else "partial",
                "Consecutive Monday-Sunday calendar weeks with activity.",
            ),
            "leetcode_total_solved": (
                overview.leetcode.total_solved or 0 if overview.leetcode.connected else 0,
                "complete" if overview.leetcode.connected else "unavailable",
                "From LeetCode profile submitStats total solved count.",
            ),
            "github_contributions": (
                overview.activity.github_contributions if gh_cov.synced else 0,
                "complete" if gh_cov.synced else "unavailable",
                gh_cov.limitation or "From persisted GitHub GraphQL contribution calendar totals.",
            ),
            "both_days": (
                overview.activity.both_days if (gh_cov.synced and lc_cov.synced) else 0,
                "complete" if (gh_cov.synced and lc_cov.synced) else "unavailable",
                "Days where both synced GitHub and LeetCode activity > 0.",
            ),
        }

        newly_earned_codes: set[str] = set()
        for spec in _ACHIEVEMENT_SPECS:
            val, quality, cov_note = metric_values[spec.metric_name]
            if quality != "unavailable" and val >= spec.threshold:
                row, created = await self._goals_repo.ensure_achievement(
                    developer_profile_id=profile.id,
                    achievement_code=spec.code,
                    title=spec.title,
                    description=spec.description,
                    category=spec.category,
                    metric_name=spec.metric_name,
                    metric_value=val,
                    threshold_value=spec.threshold,
                    earned_date=today_utc,
                    evidence_json={
                        "metric": spec.metric_name,
                        "observed_value": val,
                        "threshold": spec.threshold,
                        "window_start": overview.period.from_date.isoformat(),
                        "window_end": overview.period.to_date.isoformat(),
                    },
                    data_quality=quality,
                    coverage_note=cov_note,
                )
                if created:
                    newly_earned_codes.add(row.achievement_code)

        all_rows = await self._goals_repo.list_achievements(profile.id)
        return [
            AchievementItemResponse(
                id=row.id,
                achievement_code=row.achievement_code,
                title=row.title,
                description=row.description,
                category=row.category,  # type: ignore[arg-type]
                metric_name=row.metric_name,
                metric_value=row.metric_value,
                threshold_value=row.threshold_value,
                earned_date=row.earned_date,
                evidence=row.evidence_json or {},
                data_quality=row.data_quality,
                coverage_note=row.coverage_note,
                newly_earned=row.achievement_code in newly_earned_codes,
            )
            for row in all_rows
        ]

    async def get_progress_summary(self, slug: str) -> GoalsAndProgressSummaryResponse:
        goals = await self.list_goals(slug)
        achievements = await self.evaluate_achievements(slug)

        notifications: list[ProgressNotificationItem] = []
        for g in goals:
            if g.status == "completed":
                notifications.append(
                    ProgressNotificationItem(
                        kind="goal_completed",
                        title=f"Goal Completed: {g.title}",
                        detail=f"Reached {g.current_value} / {g.target_value} ({g.goal_type}).",
                        related_id=str(g.id),
                    )
                )
            elif g.deadline_approaching:
                notifications.append(
                    ProgressNotificationItem(
                        kind="goal_deadline_approaching",
                        title=f"Goal Deadline Approaching: {g.title}",
                        detail=f"Progress {g.current_value} / {g.target_value}; ends {g.end_date}.",
                        related_id=str(g.id),
                    )
                )
        for a in achievements:
            if a.newly_earned:
                notifications.append(
                    ProgressNotificationItem(
                        kind="achievement_earned",
                        title=f"New Achievement: {a.title}",
                        detail=f"{a.description} (Observed {a.metric_value}).",
                        related_id=a.achievement_code,
                    )
                )

        return GoalsAndProgressSummaryResponse(
            developer_slug=slug.strip().lower(),
            goals=goals,
            achievements=achievements,
            notifications=notifications,
        )
