from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore
from app.core.analytics_metrics import (
    build_daily_trends,
    build_data_availability_matrix,
    build_monthly_distribution,
    build_named_distribution,
    build_provider_weekly_series,
    build_weekday_distribution,
    build_weekly_trends,
    compute_consistency_metrics,
    compute_development_activity_metrics,
    get_metric_definitions,
)
from app.models.profile import DeveloperProfile
from app.repositories.interfaces import AnalyticsRepositoryProtocol
from app.schemas.activity import ActivityCoverageSchema, DeveloperIdentitySummary
from app.schemas.analytics import (
    DEFAULT_ANALYTICS_WINDOW_DAYS,
    MAX_ANALYTICS_RANGE_DAYS,
    AnalyticsConsistencyResponse,
    AnalyticsGitHubResponse,
    AnalyticsLeetCodeResponse,
    AnalyticsOverviewResponse,
    AnalyticsPeriod,
    AnalyticsTrendsResponse,
    GitHubAnalyticsDetail,
    LeetCodeAnalyticsDetail,
)
from app.schemas.common import DailyActivityRecord
from app.services.normalization import build_activity_coverage, classify_activity_type
from app.services.profile import _to_developer_profile_response


class AnalyticsService:
    """Computes coverage-aware developer analytics across GitHub, LeetCode, and unified records."""

    def __init__(
        self,
        repository: AnalyticsRepositoryProtocol,
        cache: CacheStore | None = None,
        ttl: CacheTTL | None = None,
    ) -> None:
        self._repo = repository
        self._cache = cache
        self._ttl = ttl or CacheTTL()

    def _session_id(self) -> UUID | None:
        val = getattr(self._repo, "session_scope_id", None)
        return val if isinstance(val, UUID) else None

    @staticmethod
    def resolve_period(
        from_date: date | None,
        to_date: date | None,
        timezone_name: str = "UTC",
    ) -> AnalyticsPeriod:
        """Resolve an inclusive local calendar date range capped at 731 days."""
        local_today = datetime.now(ZoneInfo(timezone_name)).date()
        resolved_to = to_date or local_today
        resolved_from = from_date or (
            resolved_to - timedelta(days=DEFAULT_ANALYTICS_WINDOW_DAYS)
        )
        if resolved_from > resolved_to:
            raise ValueError("from_date must be on or before to_date")
        days = (resolved_to - resolved_from).days + 1
        if (resolved_to - resolved_from).days > MAX_ANALYTICS_RANGE_DAYS:
            raise ValueError(
                f"Analytics date range must not exceed {MAX_ANALYTICS_RANGE_DAYS} days"
            )
        return AnalyticsPeriod(
            from_date=resolved_from,
            to_date=resolved_to,
            days=days,
            timezone=timezone_name,
        )

    @staticmethod
    def _to_daily_records(rows: list[object]) -> list[DailyActivityRecord]:
        return [
            DailyActivityRecord(
                activity_date=row.activity_date,  # type: ignore[attr-defined]
                github_count=row.github_count,  # type: ignore[attr-defined]
                leetcode_count=row.leetcode_count,  # type: ignore[attr-defined]
                total_activity=row.total_activity,  # type: ignore[attr-defined]
                activity_type=classify_activity_type(
                    row.github_count,  # type: ignore[attr-defined]
                    row.leetcode_count,  # type: ignore[attr-defined]
                ),
            )
            for row in rows
        ]

    @staticmethod
    def _to_identity(profile: DeveloperProfile) -> DeveloperIdentitySummary:
        return DeveloperIdentitySummary(
            slug=profile.slug,
            display_name=profile.display_name,
            timezone=profile.timezone or "UTC",
        )

    async def _build_coverage(
        self, profile: DeveloperProfile, period: AnalyticsPeriod
    ) -> ActivityCoverageSchema:
        tz_name = profile.timezone or "UTC"
        gh = profile.github_profile
        lc = profile.leetcode_profile
        gh_bounds: tuple[date | None, date | None] = (None, None)
        lc_bounds: tuple[datetime | None, datetime | None] = (None, None)
        if gh is not None:
            gh_bounds = await self._repo.get_github_coverage_bounds(gh.id)
        if lc is not None:
            lc_bounds = await self._repo.get_leetcode_coverage_bounds(lc.id)
        return build_activity_coverage(
            developer_timezone=tz_name,
            github_connected=gh is not None,
            github_last_synced_at=gh.last_synced_at if gh is not None else None,
            github_bounds=gh_bounds,
            leetcode_connected=lc is not None,
            leetcode_last_synced_at=lc.last_synced_at if lc is not None else None,
            leetcode_bounds=lc_bounds,
            start_date=period.from_date,
            end_date=period.to_date,
        )

    async def _build_github_detail(
        self,
        profile: DeveloperProfile,
        period: AnalyticsPeriod,
        coverage: ActivityCoverageSchema,
    ) -> GitHubAnalyticsDetail:
        gh = profile.github_profile
        if gh is None:
            return GitHubAnalyticsDetail(
                connected=False,
                language_distribution_available=False,
                language_distribution_note="No GitHub account linked to this developer profile.",
                limitations=["GitHub account is not linked."],
            )

        tz = ZoneInfo(period.timezone)
        start_utc = datetime.combine(period.from_date, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = datetime.combine(period.to_date, time.max, tzinfo=tz).astimezone(UTC)

        daily_totals = await self._repo.get_github_daily_totals(
            gh.id, period.from_date, period.to_date
        )
        events_total, event_counts, repo_counts = await self._repo.get_github_event_breakdown(
            gh.id, start_utc, end_utc
        )

        contributions_available = (
            coverage.github.synced and coverage.github.coverage_start is not None
        )
        total_contribs = sum(daily_totals.values()) if contributions_available else None
        active_days = (
            sum(1 for count in daily_totals.values() if count > 0)
            if contributions_available
            else None
        )

        avg_daily: float | None = None
        if (
            contributions_available
            and coverage.github.coverage_start
            and coverage.github.coverage_end
        ):
            obs_start = max(period.from_date, coverage.github.coverage_start)
            obs_end = min(period.to_date, coverage.github.coverage_end)
            if obs_start <= obs_end:
                obs_days = (obs_end - obs_start).days + 1
                cov_sum = sum(
                    val for day, val in daily_totals.items() if obs_start <= day <= obs_end
                )
                avg_daily = round(cov_sum / obs_days, 2)

        limitations: list[str] = []
        if coverage.github.limitation:
            limitations.append(coverage.github.limitation)
        limitations.append(
            "Public repository events (~recent window) and contribution-calendar "
            "counts are tracked separately."
        )
        limitations.append(
            "Repository programming language breakdown is not persisted in the current schema."
        )

        return GitHubAnalyticsDetail(
            connected=True,
            username=gh.username,
            last_synced_at=gh.last_synced_at,
            contributions_available=contributions_available,
            total_contributions=total_contribs,
            active_contribution_days=active_days,
            average_daily_contributions=avg_daily,
            public_repos=gh.public_repos,
            followers=gh.followers,
            following=gh.following,
            recent_events_count=events_total,
            event_type_distribution=build_named_distribution(event_counts),
            repository_distribution=build_named_distribution(repo_counts, limit=10),
            language_distribution_available=False,
            language_distribution_note=(
                "GitHub repository language statistics are not persisted in the current schema."
            ),
            weekly_contributions=(
                build_provider_weekly_series(
                    daily_totals,
                    period.from_date,
                    period.to_date,
                    provider="github",
                )
                if contributions_available
                else []
            ),
            limitations=limitations,
        )

    async def _build_leetcode_detail(
        self,
        profile: DeveloperProfile,
        period: AnalyticsPeriod,
        coverage: ActivityCoverageSchema,
    ) -> LeetCodeAnalyticsDetail:
        lc = profile.leetcode_profile
        if lc is None:
            return LeetCodeAnalyticsDetail(
                connected=False,
                limitations=["LeetCode account is not linked."],
            )

        daily_counts = await self._repo.get_leetcode_daily_counts(
            lc.id, period.timezone, period.from_date, period.to_date
        )
        (
            recorded_total,
            recorded_accepted,
            status_counts,
            language_counts,
        ) = await self._repo.get_leetcode_submission_breakdown(
            lc.id, period.timezone, period.from_date, period.to_date
        )

        active_days = sum(1 for val in daily_counts.values() if val > 0)
        submissions_per_active_day = (
            round(recorded_total / active_days, 2) if active_days > 0 else 0.0
        )
        recorded_rate = (
            round((recorded_accepted / recorded_total) * 100.0, 2)
            if recorded_total > 0
            else None
        )

        difficulty_dist = build_named_distribution(
            {
                "Easy": lc.easy_solved,
                "Medium": lc.medium_solved,
                "Hard": lc.hard_solved,
            }
        )

        limitations: list[str] = [
            coverage.leetcode.limitation
            or (
                "LeetCode public submission history reflects bounded "
                "recentSubmissionList records (~20 latest per sync)."
            ),
            (
                "Language distribution reflects recorded recent submissions "
                "in this period rather than lifetime problems."
            ),
        ]

        return LeetCodeAnalyticsDetail(
            connected=True,
            username=lc.username,
            last_synced_at=lc.last_synced_at,
            ranking=lc.ranking,
            total_solved=lc.total_solved,
            easy_solved=lc.easy_solved,
            medium_solved=lc.medium_solved,
            hard_solved=lc.hard_solved,
            provider_accepted_submissions=lc.accepted_submissions,
            provider_total_submissions=lc.total_submissions,
            provider_acceptance_rate=lc.acceptance_rate,
            recorded_submissions_in_range=recorded_total,
            recorded_accepted_in_range=recorded_accepted,
            recorded_acceptance_rate_in_range=recorded_rate,
            active_submission_days=active_days,
            submissions_per_active_day=submissions_per_active_day,
            difficulty_solved_distribution=difficulty_dist,
            recorded_status_distribution=build_named_distribution(status_counts),
            recorded_language_distribution=build_named_distribution(language_counts),
            weekly_submissions=build_provider_weekly_series(
                daily_counts,
                period.from_date,
                period.to_date,
                provider="leetcode",
            ),
            limitations=limitations,
        )

    async def get_overview(
        self,
        slug: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> AnalyticsOverviewResponse | None:
        """Compute full unified analytics overview for a developer slug."""
        normalized_slug = slug.strip().lower()
        profile = await self._repo.get_developer_by_slug(normalized_slug)
        if profile is None:
            return None

        tz_name = profile.timezone or "UTC"
        period = self.resolve_period(from_date, to_date, timezone_name=tz_name)

        cache_key = CacheKeys.analytics_overview(
            normalized_slug,
            period.from_date.isoformat(),
            period.to_date.isoformat(),
            session_id=self._session_id(),
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return AnalyticsOverviewResponse.model_validate(cached)

        coverage = await self._build_coverage(profile, period)
        all_rows = await self._repo.list_daily_activities(profile.id)
        all_records = self._to_daily_records(all_rows)
        records_in_range = [
            rec
            for rec in all_records
            if period.from_date <= rec.activity_date <= period.to_date
        ]

        weekday_dist = build_weekday_distribution(
            records_in_range, period.from_date, period.to_date
        )
        monthly_dist = build_monthly_distribution(
            records_in_range, period.from_date, period.to_date
        )
        activity_metrics = compute_development_activity_metrics(
            records=records_in_range,
            monthly_distribution=monthly_dist,
            coverage=coverage,
            from_date=period.from_date,
            to_date=period.to_date,
        )
        reference_date = datetime.now(ZoneInfo(tz_name)).date()
        consistency_metrics = compute_consistency_metrics(
            records_in_range=records_in_range,
            all_records=all_records,
            coverage=coverage,
            from_date=period.from_date,
            to_date=period.to_date,
            reference_date=reference_date,
        )
        github_detail = await self._build_github_detail(profile, period, coverage)
        leetcode_detail = await self._build_leetcode_detail(profile, period, coverage)

        availability = build_data_availability_matrix(
            profile=_to_developer_profile_response(profile),
            coverage=coverage,
            github_events_count=github_detail.recent_events_count,
            leetcode_submissions_count=leetcode_detail.recorded_submissions_in_range,
        )

        response = AnalyticsOverviewResponse(
            developer=self._to_identity(profile),
            period=period,
            coverage=coverage,
            data_availability=availability,
            activity=activity_metrics,
            consistency=consistency_metrics,
            weekday_distribution=weekday_dist,
            monthly_distribution=monthly_dist,
            github=github_detail,
            leetcode=leetcode_detail,
            metric_definitions=get_metric_definitions(),
            generated_at=datetime.now(UTC),
        )
        if self._cache is not None:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.analytics_seconds
            )
        return response

    async def get_trends(
        self,
        slug: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> AnalyticsTrendsResponse | None:
        """Compute daily, weekly, monthly, and weekday time-series trends."""
        normalized_slug = slug.strip().lower()
        profile = await self._repo.get_developer_by_slug(normalized_slug)
        if profile is None:
            return None

        tz_name = profile.timezone or "UTC"
        period = self.resolve_period(from_date, to_date, timezone_name=tz_name)

        cache_key = CacheKeys.analytics_trends(
            normalized_slug,
            period.from_date.isoformat(),
            period.to_date.isoformat(),
            session_id=self._session_id(),
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return AnalyticsTrendsResponse.model_validate(cached)

        coverage = await self._build_coverage(profile, period)
        rows = await self._repo.list_daily_activities(
            profile.id, start_date=period.from_date, end_date=period.to_date
        )
        records = self._to_daily_records(rows)

        response = AnalyticsTrendsResponse(
            developer=self._to_identity(profile),
            period=period,
            coverage=coverage,
            daily_trend=build_daily_trends(records, period.from_date, period.to_date),
            weekly_trend=build_weekly_trends(records, period.from_date, period.to_date),
            monthly_trend=build_monthly_distribution(records, period.from_date, period.to_date),
            weekday_distribution=build_weekday_distribution(
                records, period.from_date, period.to_date
            ),
            generated_at=datetime.now(UTC),
        )
        if self._cache is not None:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.analytics_seconds
            )
        return response

    async def get_consistency(
        self,
        slug: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> AnalyticsConsistencyResponse | None:
        """Compute coverage-scoped consistency ratios, streaks, and inactivity gaps."""
        normalized_slug = slug.strip().lower()
        profile = await self._repo.get_developer_by_slug(normalized_slug)
        if profile is None:
            return None

        tz_name = profile.timezone or "UTC"
        period = self.resolve_period(from_date, to_date, timezone_name=tz_name)

        cache_key = CacheKeys.analytics_consistency(
            normalized_slug,
            period.from_date.isoformat(),
            period.to_date.isoformat(),
            session_id=self._session_id(),
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return AnalyticsConsistencyResponse.model_validate(cached)

        coverage = await self._build_coverage(profile, period)
        all_rows = await self._repo.list_daily_activities(profile.id)
        all_records = self._to_daily_records(all_rows)
        records_in_range = [
            rec
            for rec in all_records
            if period.from_date <= rec.activity_date <= period.to_date
        ]
        reference_date = datetime.now(ZoneInfo(tz_name)).date()
        consistency = compute_consistency_metrics(
            records_in_range=records_in_range,
            all_records=all_records,
            coverage=coverage,
            from_date=period.from_date,
            to_date=period.to_date,
            reference_date=reference_date,
        )

        response = AnalyticsConsistencyResponse(
            developer=self._to_identity(profile),
            period=period,
            coverage=coverage,
            consistency=consistency,
            weekly_trend=build_weekly_trends(
                records_in_range, period.from_date, period.to_date
            ),
            monthly_trend=build_monthly_distribution(
                records_in_range, period.from_date, period.to_date
            ),
            metric_definitions=get_metric_definitions(("consistency",)),
            generated_at=datetime.now(UTC),
        )
        if self._cache is not None:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.analytics_seconds
            )
        return response

    async def get_github_analytics(
        self,
        slug: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> AnalyticsGitHubResponse | None:
        """Compute GitHub contribution and public event analytics."""
        normalized_slug = slug.strip().lower()
        profile = await self._repo.get_developer_by_slug(normalized_slug)
        if profile is None:
            return None

        tz_name = profile.timezone or "UTC"
        period = self.resolve_period(from_date, to_date, timezone_name=tz_name)

        cache_key = CacheKeys.analytics_github(
            normalized_slug,
            period.from_date.isoformat(),
            period.to_date.isoformat(),
            session_id=self._session_id(),
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return AnalyticsGitHubResponse.model_validate(cached)

        coverage = await self._build_coverage(profile, period)
        detail = await self._build_github_detail(profile, period, coverage)
        response = AnalyticsGitHubResponse(
            developer=self._to_identity(profile),
            period=period,
            coverage=coverage,
            github=detail,
            metric_definitions=get_metric_definitions(("github",)),
            generated_at=datetime.now(UTC),
        )
        if self._cache is not None:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.analytics_seconds
            )
        return response

    async def get_leetcode_analytics(
        self,
        slug: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> AnalyticsLeetCodeResponse | None:
        """Compute LeetCode solved difficulty and recorded submission analytics."""
        normalized_slug = slug.strip().lower()
        profile = await self._repo.get_developer_by_slug(normalized_slug)
        if profile is None:
            return None

        tz_name = profile.timezone or "UTC"
        period = self.resolve_period(from_date, to_date, timezone_name=tz_name)

        cache_key = CacheKeys.analytics_leetcode(
            normalized_slug,
            period.from_date.isoformat(),
            period.to_date.isoformat(),
            session_id=self._session_id(),
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return AnalyticsLeetCodeResponse.model_validate(cached)

        coverage = await self._build_coverage(profile, period)
        detail = await self._build_leetcode_detail(profile, period, coverage)
        response = AnalyticsLeetCodeResponse(
            developer=self._to_identity(profile),
            period=period,
            coverage=coverage,
            leetcode=detail,
            metric_definitions=get_metric_definitions(("leetcode",)),
            generated_at=datetime.now(UTC),
        )
        if self._cache is not None:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.analytics_seconds
            )
        return response
