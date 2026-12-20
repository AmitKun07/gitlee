from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from app.ai.context.limits import (
    MAX_CONTEXT_TOKENS_DEFAULT,
    MAX_EVENT_TYPES_IN_CONTEXT,
    MAX_INSIGHTS_IN_CONTEXT,
    MAX_LANGUAGES_IN_CONTEXT,
    MAX_REPOS_IN_CONTEXT,
)
from app.ai.context.sanitizer import (
    enforce_context_budget,
    sanitize_untrusted_text,
    strip_sensitive_fields,
)
from app.ai.schemas import GroundedDeveloperContext
from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore
from app.intelligence import IntelligenceService
from app.schemas.analytics import AnalyticsOverviewResponse
from app.services.analytics import AnalyticsService


class GroundedContextBuilder:
    """Builds sanitized, cache-aware developer snapshots from Analytics & Intelligence services."""

    def __init__(
        self,
        *,
        analytics_service: AnalyticsService,
        intelligence_service: IntelligenceService,
        cache: CacheStore | None = None,
        ttl: CacheTTL | None = None,
        max_context_tokens: int = MAX_CONTEXT_TOKENS_DEFAULT,
        session_scope_id: UUID | None = None,
    ) -> None:
        self._analytics = analytics_service
        self._intelligence = intelligence_service
        self._cache = cache
        self._ttl = ttl or CacheTTL()
        self._max_context_tokens = max_context_tokens
        self.session_scope_id = session_scope_id

    def _session_id(self) -> UUID | None:
        if isinstance(self.session_scope_id, UUID):
            return self.session_scope_id
        val = getattr(getattr(self._analytics, "_repo", None), "session_scope_id", None)
        return val if isinstance(val, UUID) else None

    @staticmethod
    def assemble_from_responses(
        *,
        overview: AnalyticsOverviewResponse,
        insights_payload: dict[str, Any],
        dimensions_payload: list[dict[str, Any]],
        max_context_tokens: int = MAX_CONTEXT_TOKENS_DEFAULT,
    ) -> GroundedDeveloperContext:
        """Assemble and sanitize a GroundedDeveloperContext from verified service responses."""
        gh = overview.github
        lc = overview.leetcode
        act = overview.activity
        cons = overview.consistency

        raw_context = GroundedDeveloperContext(
            developer={
                "slug": overview.developer.slug,
                "display_name": sanitize_untrusted_text(
                    overview.developer.display_name, max_length=120
                ),
                "timezone": overview.developer.timezone,
                "github_connected": gh.connected,
                "leetcode_connected": lc.connected,
            },
            period={
                "from_date": overview.period.from_date.isoformat(),
                "to_date": overview.period.to_date.isoformat(),
                "days": overview.period.days,
                "timezone": overview.period.timezone,
            },
            coverage=strip_sensitive_fields(overview.coverage.model_dump(mode="json")),
            activity_summary={
                "total_recorded_contributions": act.total_recorded_contributions,
                "github_contributions": act.github_contributions,
                "leetcode_submissions": act.leetcode_submissions,
                "active_days": act.active_days,
                "inactive_days_within_coverage": act.inactive_days_within_coverage,
                "observed_coverage_days": act.observed_coverage_days,
                "daily_average_over_coverage": act.daily_average_over_coverage,
                "average_per_active_day": act.average_per_active_day,
                "weekly_average": act.weekly_average,
                "monthly_average": act.monthly_average,
                "most_active_day": act.most_active_day.isoformat() if act.most_active_day else None,
                "most_active_day_count": act.most_active_day_count,
                "github_only_days": act.github_only_days,
                "leetcode_only_days": act.leetcode_only_days,
                "both_days": act.both_days,
            },
            consistency={
                "current_streak": cons.current_streak,
                "longest_streak": cons.longest_streak,
                "github_longest_streak": cons.github_longest_streak,
                "leetcode_longest_streak": cons.leetcode_longest_streak,
                "observed_coverage_days": cons.observed_coverage_days,
                "active_days_in_coverage": cons.active_days_in_coverage,
                "inactive_days_in_coverage": cons.inactive_days_in_coverage,
                "active_day_ratio": cons.active_day_ratio,
                "weekly_consistency_ratio": cons.weekly_consistency_ratio,
                "monthly_consistency_ratio": cons.monthly_consistency_ratio,
                "active_weeks": cons.active_weeks,
                "observed_weeks": cons.observed_weeks,
                "consecutive_active_weeks": cons.consecutive_active_weeks,
                "longest_inactivity_gap_days": cons.longest_inactivity_gap_days,
            },
            github={
                "connected": gh.connected,
                "contributions_available": gh.contributions_available,
                "total_contributions": gh.total_contributions,
                "active_contribution_days": gh.active_contribution_days,
                "average_daily_contributions": gh.average_daily_contributions,
                "public_repos": gh.public_repos,
                "recent_events_count": gh.recent_events_count,
                "language_distribution_available": gh.language_distribution_available,
                "language_distribution_note": gh.language_distribution_note,
                "top_event_types": [
                    {
                        "name": sanitize_untrusted_text(item.name, max_length=64),
                        "count": item.count,
                        "percentage": item.percentage,
                    }
                    for item in gh.event_type_distribution[:MAX_EVENT_TYPES_IN_CONTEXT]
                ],
                "top_repositories": [
                    {
                        "name": sanitize_untrusted_text(item.name, max_length=120),
                        "count": item.count,
                        "percentage": item.percentage,
                    }
                    for item in gh.repository_distribution[:MAX_REPOS_IN_CONTEXT]
                ],
                "limitations": list(gh.limitations),
            },
            leetcode={
                "connected": lc.connected,
                "ranking": lc.ranking,
                "total_solved": lc.total_solved,
                "easy_solved": lc.easy_solved,
                "medium_solved": lc.medium_solved,
                "hard_solved": lc.hard_solved,
                "provider_acceptance_rate": lc.provider_acceptance_rate,
                "recorded_submissions_in_range": lc.recorded_submissions_in_range,
                "recorded_accepted_in_range": lc.recorded_accepted_in_range,
                "recorded_acceptance_rate_in_range": lc.recorded_acceptance_rate_in_range,
                "active_submission_days": lc.active_submission_days,
                "recent_languages": [
                    {
                        "name": sanitize_untrusted_text(item.name, max_length=64),
                        "count": item.count,
                        "percentage": item.percentage,
                    }
                    for item in lc.recorded_language_distribution[:MAX_LANGUAGES_IN_CONTEXT]
                ],
                "limitations": list(lc.limitations),
            },
            dimensions=strip_sensitive_fields(dimensions_payload),
            trend_comparisons=strip_sensitive_fields(
                insights_payload.get("trend_comparisons", [])
            ),
            insights=strip_sensitive_fields(
                insights_payload.get("insights", [])[:MAX_INSIGHTS_IN_CONTEXT]
            ),
            limitations=strip_sensitive_fields(insights_payload.get("limitations", [])),
            context_generated_at=datetime.now(UTC),
        )
        return enforce_context_budget(raw_context, max_tokens=max_context_tokens)

    async def build_context(
        self,
        slug: str,
        *,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> GroundedDeveloperContext | None:
        """Load developer analytics + intelligence and return a cached sanitized snapshot."""
        clean_slug = slug.strip().lower()
        overview = await self._analytics.get_overview(
            clean_slug, from_date=from_date, to_date=to_date
        )
        if overview is None:
            return None

        cache_key = CacheKeys.ai_context(
            clean_slug,
            overview.period.from_date.isoformat(),
            overview.period.to_date.isoformat(),
            session_id=self._session_id(),
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return GroundedDeveloperContext.model_validate(cached)

        report = await self._intelligence.get_insights(
            clean_slug,
            from_date=overview.period.from_date,
            to_date=overview.period.to_date,
        )
        dev_profile = await self._intelligence.get_development_profile(
            clean_slug,
            from_date=overview.period.from_date,
            to_date=overview.period.to_date,
        )

        insights_dict = report.model_dump(mode="json") if report is not None else {}
        dimensions_list = (
            [d.model_dump(mode="json") for d in dev_profile.dimensions]
            if dev_profile is not None
            else []
        )

        context = self.assemble_from_responses(
            overview=overview,
            insights_payload=insights_dict,
            dimensions_payload=dimensions_list,
            max_context_tokens=self._max_context_tokens,
        )
        if self._cache is not None:
            await self._cache.set_json(
                cache_key, context.model_dump(mode="json"), self._ttl.ai_context_seconds
            )
        return context
