from datetime import UTC, date, datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo

from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore
from app.models.profile import DeveloperProfile
from app.repositories.interfaces import (
    DailyActivityRepositoryProtocol,
    GitHubActivityRepositoryProtocol,
    GitHubEventRepositoryProtocol,
    LeetCodeSubmissionRepositoryProtocol,
    ProfileRepositoryProtocol,
)
from app.schemas.activity import (
    ActivityCoverageSchema,
    ActivityDateRange,
    ActivityDayItem,
    ActivityRebuildResponse,
    ActivityStreaksResponse,
    ActivitySummaryResponse,
    DeveloperIdentitySummary,
    UnifiedCalendarResponse,
)
from app.schemas.common import (
    DailyActivityRecord,
    GitHubActivityRecord,
    GitHubEventRecord,
    LeetCodeSubmissionRecord,
    ensure_utc_datetime,
)
from app.schemas.profile import (
    GitHubContributionsResponse,
    GitHubRecentActivityResponse,
    LeetCodeSubmissionsResponse,
)
from app.services.normalization import (
    aggregate_daily_activities,
    build_activity_coverage,
    calculate_activity_intensity,
    classify_activity_type,
    compute_activity_streaks,
    compute_activity_summary,
)


class ActivityService:
    """Business logic for provider activity retrieval, unified rebuilds, and calendar metrics."""

    def __init__(
        self,
        profile_repo: ProfileRepositoryProtocol,
        github_activity_repo: GitHubActivityRepositoryProtocol,
        leetcode_submission_repo: LeetCodeSubmissionRepositoryProtocol,
        daily_activity_repo: DailyActivityRepositoryProtocol,
        github_event_repo: GitHubEventRepositoryProtocol | None = None,
        cache: CacheStore | None = None,
        ttl: CacheTTL | None = None,
    ) -> None:
        self._profile_repo = profile_repo
        self._github_repo = github_activity_repo
        self._github_event_repo = github_event_repo
        self._leetcode_repo = leetcode_submission_repo
        self._daily_repo = daily_activity_repo
        self._cache = cache
        self._ttl = ttl or CacheTTL()

    async def get_developer_identity(self, username: str) -> DeveloperIdentitySummary | None:
        """Return lightweight developer identity metadata without touching DB in handlers."""
        profile = await self._profile_repo.get_by_slug(username)
        if profile is None:
            return None
        return DeveloperIdentitySummary(
            slug=profile.slug,
            display_name=profile.display_name,
            timezone=profile.timezone,
        )

    def _session_id(self) -> UUID | None:
        val = getattr(self._profile_repo, "session_scope_id", None)
        return val if isinstance(val, UUID) else None

    async def invalidate_activity_cache(self, slug: str) -> None:
        """Invalidate unified activity, analytics, intelligence, AI, and comparison caches."""
        if self._cache is None:
            return
        sid = self._session_id()
        for pattern in CacheKeys.comparison_patterns(slug, session_id=sid):
            await self._cache.delete_pattern(pattern)
        await self._cache.delete_pattern(CacheKeys.analytics_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.intelligence_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.ai_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.activity_pattern(slug, session_id=sid))

    async def get_github_contributions(
        self,
        username: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> GitHubContributionsResponse | None:
        """Fetch persisted GitHub contributions with Redis cache-aside."""
        cache_key = CacheKeys.github_contributions(
            username,
            start_date.isoformat() if start_date else "all",
            end_date.isoformat() if end_date else "all",
            session_id=self._session_id(),
        )
        if self._cache:
            cached = await self._cache.get_json(cache_key)
            if isinstance(cached, dict):
                return GitHubContributionsResponse.model_validate(cached)

        gh_profile = await self._profile_repo.get_github_profile_by_username(username)
        if gh_profile is None:
            return None

        rows = await self._github_repo.list_for_profile(
            gh_profile.id, start_date=start_date, end_date=end_date
        )
        items = [
            GitHubActivityRecord(
                date=row.activity_date,
                contribution_count=row.contribution_count,
                contribution_type=row.contribution_type,
            )
            for row in rows
        ]
        response = GitHubContributionsResponse(
            username=gh_profile.username,
            total_contributions=sum(
                item.contribution_count for item in items if item.contribution_type == "total"
            ),
            items=items,
        )
        if self._cache:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.activity_seconds
            )
        return response

    async def get_github_activity(
        self,
        username: str,
        limit: int = 30,
    ) -> GitHubRecentActivityResponse | None:
        """Fetch persisted recent GitHub public events with Redis cache-aside."""
        cache_key = CacheKeys.github_activity(
            username, limit=limit, session_id=self._session_id()
        )
        if self._cache:
            cached = await self._cache.get_json(cache_key)
            if isinstance(cached, dict):
                return GitHubRecentActivityResponse.model_validate(cached)

        gh_profile = await self._profile_repo.get_github_profile_by_username(username)
        if gh_profile is None:
            return None

        rows = (
            await self._github_event_repo.list_recent_for_profile(gh_profile.id, limit=limit)
            if self._github_event_repo is not None
            else []
        )
        items = [
            GitHubEventRecord(
                event_id=row.provider_event_id,
                event_type=row.event_type,
                repo_name=row.repo_name,
                occurred_at=ensure_utc_datetime(row.occurred_at),
                branch=row.branch,
                commit_count=row.commit_count,
                commits=row.commits_json or [],
            )
            for row in rows
        ]
        response = GitHubRecentActivityResponse(
            username=gh_profile.username,
            total_events=len(items),
            items=items,
        )
        if self._cache:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.activity_seconds
            )
        return response

    async def get_leetcode_submissions(
        self,
        username: str,
        limit: int = 50,
        offset: int = 0,
        difficulty: str | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> LeetCodeSubmissionsResponse | None:
        """Fetch persisted LeetCode submissions with filters, pagination, and Redis cache."""
        cache_key = CacheKeys.leetcode_submissions(
            username,
            limit=limit,
            offset=offset,
            difficulty=difficulty,
            status=status,
            start_date=start_date.isoformat() if start_date else "all",
            end_date=end_date.isoformat() if end_date else "all",
            session_id=self._session_id(),
        )
        if self._cache:
            cached = await self._cache.get_json(cache_key)
            if isinstance(cached, dict):
                return LeetCodeSubmissionsResponse.model_validate(cached)

        lc_profile = await self._profile_repo.get_leetcode_profile_by_username(username)
        if lc_profile is None:
            return None

        rows = await self._leetcode_repo.list_for_profile(
            lc_profile.id,
            limit=limit,
            offset=offset,
            difficulty=difficulty,
            status=status,
            start_date=start_date,
            end_date=end_date,
        )
        total = await self._leetcode_repo.count_for_profile(
            lc_profile.id,
            difficulty=difficulty,
            status=status,
            start_date=start_date,
            end_date=end_date,
        )
        items = [
            LeetCodeSubmissionRecord(
                submission_id=row.provider_submission_id,
                problem_title=row.problem_title,
                problem_slug=row.problem_slug,
                difficulty=row.difficulty,
                status=row.status,
                language=row.language,
                submitted_at=ensure_utc_datetime(row.submitted_at),
            )
            for row in rows
        ]
        response = LeetCodeSubmissionsResponse(
            username=lc_profile.username,
            total_submissions=total,
            limit=limit,
            offset=offset,
            items=items,
        )
        if self._cache:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.activity_seconds
            )
        return response

    @staticmethod
    def _local_range_to_utc_bounds(
        timezone_name: str,
        start_date: date | None,
        end_date: date | None,
    ) -> tuple[datetime | None, datetime | None]:
        tz = ZoneInfo(timezone_name)
        start_utc = (
            datetime.combine(start_date, time.min, tzinfo=tz).astimezone(UTC)
            if start_date is not None
            else None
        )
        end_utc = (
            datetime.combine(end_date, time.max, tzinfo=tz).astimezone(UTC)
            if end_date is not None
            else None
        )
        return start_utc, end_utc

    @staticmethod
    def _to_daily_records(rows: list[object]) -> list[DailyActivityRecord]:
        return [
            DailyActivityRecord(
                activity_date=row.activity_date,  # type: ignore[attr-defined]
                github_count=row.github_count,  # type: ignore[attr-defined]
                leetcode_count=row.leetcode_count,  # type: ignore[attr-defined]
                total_activity=row.github_count + row.leetcode_count,  # type: ignore[attr-defined]
                activity_type=classify_activity_type(
                    row.github_count, row.leetcode_count  # type: ignore[attr-defined]
                ),
                timezone=row.timezone,  # type: ignore[attr-defined]
            )
            for row in rows
        ]

    async def get_activity_coverage(
        self,
        developer: DeveloperProfile,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> ActivityCoverageSchema:
        """Build truthful provider coverage metadata from persisted records and sync timestamps."""
        gh_profile = developer.github_profile
        gh_bounds = (
            await self._github_repo.get_coverage_bounds(gh_profile.id)
            if gh_profile is not None
            else (None, None)
        )
        lc_profile = developer.leetcode_profile
        lc_bounds = (
            await self._leetcode_repo.get_coverage_bounds(lc_profile.id)
            if lc_profile is not None
            else (None, None)
        )
        return build_activity_coverage(
            developer_timezone=developer.timezone or "UTC",
            github_connected=gh_profile is not None,
            github_last_synced_at=gh_profile.last_synced_at if gh_profile is not None else None,
            github_bounds=gh_bounds,
            leetcode_connected=lc_profile is not None,
            leetcode_last_synced_at=lc_profile.last_synced_at if lc_profile is not None else None,
            leetcode_bounds=lc_bounds,
            start_date=start_date,
            end_date=end_date,
        )

    async def _rebuild_for_profile(
        self,
        profile: DeveloperProfile,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> ActivityRebuildResponse:
        tz_name = profile.timezone or "UTC"
        gh_records: list[GitHubActivityRecord] = []
        if profile.github_profile is not None:
            gh_rows = await self._github_repo.list_for_profile(
                profile.github_profile.id, start_date=start_date, end_date=end_date
            )
            gh_records = [
                GitHubActivityRecord(
                    date=row.activity_date,
                    contribution_count=row.contribution_count,
                    contribution_type=row.contribution_type,
                )
                for row in gh_rows
                if row.contribution_type == "total"
            ]

        lc_records: list[LeetCodeSubmissionRecord] = []
        if profile.leetcode_profile is not None:
            start_utc, end_utc = self._local_range_to_utc_bounds(tz_name, start_date, end_date)
            lc_rows = await self._leetcode_repo.list_for_calendar(
                profile.leetcode_profile.id, start_utc=start_utc, end_utc=end_utc
            )
            lc_records = [
                LeetCodeSubmissionRecord(
                    submission_id=row.provider_submission_id,
                    problem_title=row.problem_title,
                    problem_slug=row.problem_slug,
                    difficulty=row.difficulty,
                    status=row.status,
                    language=row.language,
                    submitted_at=ensure_utc_datetime(row.submitted_at),
                )
                for row in lc_rows
            ]

        aggregated = aggregate_daily_activities(
            gh_records,
            lc_records,
            timezone_name=tz_name,
            accepted_only=False,
            start_date=start_date,
            end_date=end_date,
        )
        updated_count = await self._daily_repo.upsert_daily_activities(profile.id, aggregated)
        keep_dates = {rec.activity_date for rec in aggregated}
        await self._daily_repo.delete_stale_for_range(
            profile.id,
            keep_dates=keep_dates,
            start_date=start_date,
            end_date=end_date,
        )
        await self.invalidate_activity_cache(profile.slug)

        return ActivityRebuildResponse(
            developer_slug=profile.slug,
            status="completed",
            timezone=tz_name,
            range=ActivityDateRange(start_date=start_date, end_date=end_date),
            days_updated=updated_count,
        )

    async def rebuild_developer_activity(
        self,
        developer_slug: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> ActivityRebuildResponse | None:
        """Rebuild unified daily activity rows for a developer slug within an optional range."""
        profile = await self._profile_repo.get_by_slug(developer_slug)
        if profile is None:
            return None
        return await self._rebuild_for_profile(profile, start_date=start_date, end_date=end_date)

    async def rebuild_developer_activity_by_id(
        self,
        developer_profile_id: UUID,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> ActivityRebuildResponse | None:
        """Rebuild unified daily activity rows for a developer UUID within an optional range."""
        profile = await self._profile_repo.get_by_id(developer_profile_id)
        if profile is None:
            return None
        return await self._rebuild_for_profile(profile, start_date=start_date, end_date=end_date)

    async def rebuild_daily_calendar(
        self,
        username: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        """Rebuild unified daily activity rows and return the number of updated days."""
        result = await self.rebuild_developer_activity(
            username, start_date=start_date, end_date=end_date
        )
        return result.days_updated if result is not None else 0

    async def get_activity_calendar(
        self,
        username: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> UnifiedCalendarResponse | None:
        """Return the unified contribution calendar for a Gitlee developer slug."""
        profile = await self._profile_repo.get_by_slug(username)
        if profile is None:
            return None

        cache_key = CacheKeys.activity_calendar(
            profile.slug,
            timezone_name=profile.timezone,
            start_date=start_date.isoformat() if start_date else None,
            end_date=end_date.isoformat() if end_date else None,
            session_id=self._session_id(),
        )
        if self._cache:
            cached = await self._cache.get_json(cache_key)
            if isinstance(cached, dict):
                return UnifiedCalendarResponse.model_validate(cached)

        rows = await self._daily_repo.list_calendar(
            profile.id, start_date=start_date, end_date=end_date
        )
        records = self._to_daily_records(rows)
        summary = compute_activity_summary(records)
        days = [
            ActivityDayItem(
                date=rec.activity_date,
                timezone=rec.timezone,
                github_count=rec.github_count,
                leetcode_count=rec.leetcode_count,
                total_activity=rec.total_activity,
                activity_type=rec.activity_type,
                intensity=calculate_activity_intensity(rec.total_activity),
            )
            for rec in records
        ]
        coverage = await self.get_activity_coverage(
            profile, start_date=start_date, end_date=end_date
        )
        response = UnifiedCalendarResponse(
            developer=DeveloperIdentitySummary(
                slug=profile.slug,
                display_name=profile.display_name,
                timezone=profile.timezone,
            ),
            range=ActivityDateRange(start_date=start_date, end_date=end_date),
            summary=summary,
            days=days,
            coverage=coverage,
        )
        if self._cache:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.calendar_seconds
            )
        return response

    async def get_activity_summary(
        self,
        username: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        reference_date: date | None = None,
    ) -> ActivitySummaryResponse | None:
        """Return cross-platform summary metrics, streaks, and provider coverage."""
        profile = await self._profile_repo.get_by_slug(username)
        if profile is None:
            return None

        cache_key = CacheKeys.activity_summary(
            profile.slug,
            timezone_name=profile.timezone,
            start_date=start_date.isoformat() if start_date else None,
            end_date=end_date.isoformat() if end_date else None,
            session_id=self._session_id(),
        )
        if self._cache and reference_date is None:
            cached = await self._cache.get_json(cache_key)
            if isinstance(cached, dict):
                return ActivitySummaryResponse.model_validate(cached)

        ranged_rows = await self._daily_repo.list_calendar(
            profile.id, start_date=start_date, end_date=end_date
        )
        ranged_records = self._to_daily_records(ranged_rows)
        summary = compute_activity_summary(ranged_records)

        if start_date is None and end_date is None:
            streak_records = ranged_records
        else:
            all_rows = await self._daily_repo.list_calendar(profile.id)
            streak_records = self._to_daily_records(all_rows)
        streaks = compute_activity_streaks(
            streak_records, timezone_name=profile.timezone, reference_date=reference_date
        )
        coverage = await self.get_activity_coverage(
            profile, start_date=start_date, end_date=end_date
        )
        response = ActivitySummaryResponse(
            developer=DeveloperIdentitySummary(
                slug=profile.slug,
                display_name=profile.display_name,
                timezone=profile.timezone,
            ),
            range=ActivityDateRange(start_date=start_date, end_date=end_date),
            summary=summary,
            streaks=streaks,
            coverage=coverage,
        )
        if self._cache and reference_date is None:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.calendar_seconds
            )
        return response

    async def get_activity_streaks(
        self,
        username: str,
        *,
        reference_date: date | None = None,
    ) -> ActivityStreaksResponse | None:
        """Return timezone-aware current and longest streaks plus coverage metadata."""
        profile = await self._profile_repo.get_by_slug(username)
        if profile is None:
            return None

        cache_key = CacheKeys.activity_streaks(
            profile.slug,
            timezone_name=profile.timezone,
            reference_date=reference_date.isoformat() if reference_date else None,
            session_id=self._session_id(),
        )
        if self._cache:
            cached = await self._cache.get_json(cache_key)
            if isinstance(cached, dict):
                return ActivityStreaksResponse.model_validate(cached)

        rows = await self._daily_repo.list_calendar(profile.id)
        records = self._to_daily_records(rows)
        streaks = compute_activity_streaks(
            records, timezone_name=profile.timezone, reference_date=reference_date
        )
        coverage = await self.get_activity_coverage(profile)
        response = ActivityStreaksResponse(
            developer=DeveloperIdentitySummary(
                slug=profile.slug,
                display_name=profile.display_name,
                timezone=profile.timezone,
            ),
            streaks=streaks,
            coverage=coverage,
        )
        if self._cache:
            await self._cache.set_json(
                cache_key, response.model_dump(mode="json"), self._ttl.calendar_seconds
            )
        return response
