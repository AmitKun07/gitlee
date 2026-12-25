import logging
from datetime import UTC, date, datetime
from uuid import UUID

from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore
from app.integrations.github.adapters import (
    GitHubActivityAdapterProtocol,
    GitHubContributionAdapterProtocol,
    GitHubProfileAdapterProtocol,
)
from app.integrations.leetcode.adapters import (
    LeetCodeProfileAdapterProtocol,
    LeetCodeStatisticsAdapterProtocol,
    LeetCodeSubmissionAdapterProtocol,
)
from app.models.sync_job import SyncJob
from app.repositories.interfaces import (
    GitHubActivityRepositoryProtocol,
    GitHubEventRepositoryProtocol,
    LeetCodeSubmissionRepositoryProtocol,
    ProfileRepositoryProtocol,
    SyncJobRepositoryProtocol,
)
from app.schemas.common import (
    LeetCodeProfileData,
    LeetCodeStatsRecord,
    NormalizedDeveloperProfile,
)
from app.services.activity import ActivityService

logger = logging.getLogger(__name__)


class SyncOrchestrationService:
    """Coordinates idempotent provider synchronization and SyncJob status tracking."""

    def __init__(
        self,
        profile_repo: ProfileRepositoryProtocol,
        github_activity_repo: GitHubActivityRepositoryProtocol,
        leetcode_submission_repo: LeetCodeSubmissionRepositoryProtocol,
        sync_job_repo: SyncJobRepositoryProtocol,
        activity_service: ActivityService,
        github_event_repo: GitHubEventRepositoryProtocol | None = None,
        cache: CacheStore | None = None,
        ttl: CacheTTL | None = None,
    ) -> None:
        self._profile_repo = profile_repo
        self._github_activity_repo = github_activity_repo
        self._github_event_repo = github_event_repo
        self._leetcode_submission_repo = leetcode_submission_repo
        self._sync_job_repo = sync_job_repo
        self._activity_service = activity_service
        self._cache = cache
        self._ttl = ttl or CacheTTL()

    def _session_id(self) -> UUID | None:
        val = getattr(self._profile_repo, "session_scope_id", None)
        return val if isinstance(val, UUID) else None

    async def _invalidate_github_cache(
        self, developer_slug: str, github_username: str, profile_id: UUID | None = None
    ) -> None:
        if self._cache is None:
            return
        uname = github_username.lower()
        slug = developer_slug.lower()
        sid = self._session_id()
        scope = CacheKeys._scope(sid)
        await self._cache.delete(CacheKeys.github_profile(uname, session_id=sid))
        await self._cache.delete(CacheKeys.developer_profile(slug, session_id=sid))
        if profile_id is not None:
            await self._cache.delete(CacheKeys.developer_profile_by_id(profile_id, session_id=sid))
        await self._cache.delete(CacheKeys.profile_lookup("github", uname, session_id=sid))
        await self._cache.delete_pattern(f"{scope}:github:contributions:{uname}:*")
        await self._cache.delete_pattern(f"{scope}:github:activity:{uname}:*")
        await self._cache.delete_pattern(CacheKeys.activity_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.analytics_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.intelligence_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.ai_pattern(slug, session_id=sid))
        for pattern in CacheKeys.comparison_patterns(slug, session_id=sid):
            await self._cache.delete_pattern(pattern)

    async def _invalidate_leetcode_cache(
        self, developer_slug: str, leetcode_username: str, profile_id: UUID | None = None
    ) -> None:
        if self._cache is None:
            return
        uname = leetcode_username.lower()
        slug = developer_slug.lower()
        sid = self._session_id()
        scope = CacheKeys._scope(sid)
        await self._cache.delete(CacheKeys.leetcode_profile(uname, session_id=sid))
        await self._cache.delete(CacheKeys.leetcode_statistics(uname, session_id=sid))
        await self._cache.delete(CacheKeys.leetcode_activity(uname, session_id=sid))
        await self._cache.delete(CacheKeys.developer_profile(slug, session_id=sid))
        if profile_id is not None:
            await self._cache.delete(CacheKeys.developer_profile_by_id(profile_id, session_id=sid))
        await self._cache.delete(CacheKeys.profile_lookup("leetcode", uname, session_id=sid))
        await self._cache.delete_pattern(f"{scope}:leetcode:submissions:{uname}:*")
        await self._cache.delete_pattern(CacheKeys.activity_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.analytics_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.intelligence_pattern(slug, session_id=sid))
        await self._cache.delete_pattern(CacheKeys.ai_pattern(slug, session_id=sid))
        for pattern in CacheKeys.comparison_patterns(slug, session_id=sid):
            await self._cache.delete_pattern(pattern)

    async def _safe_rebuild_calendar(self, developer_slug: str) -> None:
        """Rebuild unified activity without failing a succeeded provider sync."""
        try:
            await self._activity_service.rebuild_daily_calendar(developer_slug)
        except Exception as exc:
            logger.warning(
                "Unified activity rebuild failed after provider sync for %s: %s",
                developer_slug,
                exc,
            )

    async def sync_github_user(
        self,
        *,
        developer_slug: str,
        github_username: str,
        profile_adapter: GitHubProfileAdapterProtocol,
        contribution_adapter: GitHubContributionAdapterProtocol,
        activity_adapter: GitHubActivityAdapterProtocol | None = None,
        job_id: UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        include_contributions: bool = True,
        include_activity: bool = True,
        idempotency_key: str | None = None,
        celery_task_id: str | None = None,
    ) -> SyncJob:
        """Orchestrate an idempotent GitHub sync across profile, contributions, and events."""
        profile = await self._profile_repo.get_or_create(
            slug=developer_slug, display_name=developer_slug
        )

        if job_id is not None:
            job = await self._sync_job_repo.get_by_id(job_id)
            if job is None:
                raise ValueError(f"SyncJob {job_id} not found")
        else:
            job = await self._sync_job_repo.create_job(
                developer_profile_id=profile.id,
                provider="github",
                idempotency_key=idempotency_key,
                window_start=(
                    datetime.combine(start_date, datetime.min.time(), tzinfo=UTC)
                    if start_date
                    else None
                ),
                window_end=(
                    datetime.combine(end_date, datetime.max.time(), tzinfo=UTC)
                    if end_date
                    else datetime.now(UTC)
                ),
            )

        if job.status == "succeeded":
            return job

        await self._sync_job_repo.mark_running(job.id, celery_task_id=celery_task_id)
        try:
            if hasattr(profile_adapter, "get_profile_details"):
                profile_data = await profile_adapter.get_profile_details(github_username)
            else:
                profile_data = await profile_adapter.get_profile(github_username)

            gh_profile = await self._profile_repo.upsert_github_profile(profile.id, profile_data)
            processed = 1

            if (
                include_activity
                and activity_adapter is not None
                and self._github_event_repo is not None
            ):
                events = await activity_adapter.get_recent_events(github_username)
                processed += await self._github_event_repo.upsert_events(gh_profile.id, events)

            if include_contributions:
                contributions = await contribution_adapter.get_contributions(
                    github_username, start_date=start_date, end_date=end_date
                )
                processed += await self._github_activity_repo.upsert_activities(
                    gh_profile.id, contributions
                )
                await self._safe_rebuild_calendar(developer_slug)

            await self._invalidate_github_cache(developer_slug, github_username, profile.id)
            return await self._sync_job_repo.mark_succeeded(job.id, records_processed=processed)
        except Exception as exc:
            await self._invalidate_github_cache(developer_slug, github_username, profile.id)
            await self._sync_job_repo.mark_failed(job.id, str(exc))
            raise

    async def sync_leetcode_user(
        self,
        *,
        developer_slug: str,
        leetcode_username: str,
        profile_adapter: LeetCodeProfileAdapterProtocol,
        submission_adapter: LeetCodeSubmissionAdapterProtocol,
        statistics_adapter: LeetCodeStatisticsAdapterProtocol,
        job_id: UUID | None = None,
        limit: int = 20,
        include_profile: bool = True,
        include_submissions: bool = True,
        include_statistics: bool = True,
        idempotency_key: str | None = None,
        celery_task_id: str | None = None,
    ) -> SyncJob:
        """Orchestrate an idempotent LeetCode sync across profile, stats, and submissions."""
        cleaned_username = leetcode_username.strip()
        if not cleaned_username:
            raise ValueError("leetcode_username must not be empty")

        profile = await self._profile_repo.get_or_create(
            slug=developer_slug, display_name=developer_slug
        )

        if job_id is not None:
            job = await self._sync_job_repo.get_by_id(job_id)
            if job is None:
                raise ValueError(f"SyncJob {job_id} not found")
        else:
            job = await self._sync_job_repo.create_job(
                developer_profile_id=profile.id,
                provider="leetcode",
                idempotency_key=idempotency_key,
                window_end=datetime.now(UTC),
            )

        if job.status == "succeeded":
            return job

        await self._sync_job_repo.mark_running(job.id, celery_task_id=celery_task_id)
        try:
            profile_data: LeetCodeProfileData | NormalizedDeveloperProfile | None = None
            stats: LeetCodeStatsRecord | None = None
            processed = 0

            if include_profile:
                if hasattr(profile_adapter, "get_profile_details"):
                    profile_data = await profile_adapter.get_profile_details(cleaned_username)
                else:
                    profile_data = await profile_adapter.get_profile(cleaned_username)
                processed += 1

            if include_statistics:
                stats = await statistics_adapter.get_statistics(cleaned_username)
                processed += 1

            lc_profile = await self._profile_repo.upsert_leetcode_profile(
                profile.id,
                profile_data,
                stats=stats,
                username_hint=cleaned_username,
            )

            if include_submissions:
                submissions = await submission_adapter.get_submissions(
                    cleaned_username, limit=limit
                )
                processed += await self._leetcode_submission_repo.upsert_submissions(
                    lc_profile.id, submissions
                )
                await self._safe_rebuild_calendar(developer_slug)

            await self._invalidate_leetcode_cache(developer_slug, cleaned_username, profile.id)
            return await self._sync_job_repo.mark_succeeded(job.id, records_processed=processed)
        except Exception as exc:
            await self._sync_job_repo.mark_failed(job.id, str(exc))
            raise
