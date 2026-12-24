import asyncio
import logging
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.cache.redis import RedisManager
from app.cache.store import CacheStore
from app.core.config import get_settings
from app.integrations.base import ProviderConnectionError, ProviderRateLimitError
from app.integrations.github import (
    GitHubActivityAdapter,
    GitHubClient,
    GitHubContributionAdapter,
    GitHubProfileAdapter,
)
from app.integrations.leetcode import (
    LeetCodeClient,
    LeetCodeProfileAdapter,
    LeetCodeStatisticsAdapter,
    LeetCodeSubmissionAdapter,
)
from app.repositories.activity import (
    DailyActivityRepository,
    GitHubActivityRepository,
    GitHubEventRepository,
    LeetCodeSubmissionRepository,
)
from app.repositories.profile import ProfileRepository
from app.repositories.sync_job import SyncJobRepository
from app.services.activity import ActivityService
from app.services.sync import SyncOrchestrationService
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def build_sync_idempotency_key(provider: str, username: str, window_bucket: str) -> str:
    """Create a deterministic idempotency key for scheduled or manual sync jobs."""
    return f"gitlee:sync:{provider.lower()}:{username.lower()}:{window_bucket}"


def _build_task_session_factory() -> tuple[Any, async_sessionmaker[AsyncSession]]:
    settings = get_settings()
    engine = create_async_engine(
        settings.async_database_url,
        poolclass=NullPool,
        connect_args=settings.async_database_connect_args,
    )
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine, session_factory


async def _execute_github_sync_async(
    *,
    job_id: str,
    developer_slug: str,
    github_username: str,
    start_date_iso: str | None = None,
    end_date_iso: str | None = None,
    include_contributions: bool = True,
    include_activity: bool = True,
    session_scope_id: str | None = None,
    celery_task_id: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    engine, session_factory = _build_task_session_factory()
    task_redis = RedisManager()
    cache_store = CacheStore(manager=task_redis)
    client = GitHubClient(settings=settings)

    parsed_job_id = UUID(job_id)
    parsed_session_id = UUID(session_scope_id) if session_scope_id else None
    parsed_start = date.fromisoformat(start_date_iso) if start_date_iso else None
    parsed_end = date.fromisoformat(end_date_iso) if end_date_iso else None

    try:
        async with session_factory() as session:
            profile_repo = ProfileRepository(session, session_scope_id=parsed_session_id)
            gh_activity_repo = GitHubActivityRepository(session)
            gh_event_repo = GitHubEventRepository(session)
            lc_sub_repo = LeetCodeSubmissionRepository(session)
            daily_repo = DailyActivityRepository(session)
            sync_repo = SyncJobRepository(session, session_scope_id=parsed_session_id)

            activity_service = ActivityService(
                profile_repo=profile_repo,
                github_activity_repo=gh_activity_repo,
                leetcode_submission_repo=lc_sub_repo,
                daily_activity_repo=daily_repo,
                github_event_repo=gh_event_repo,
                cache=cache_store,
            )
            orchestrator = SyncOrchestrationService(
                profile_repo=profile_repo,
                github_activity_repo=gh_activity_repo,
                leetcode_submission_repo=lc_sub_repo,
                sync_job_repo=sync_repo,
                activity_service=activity_service,
                github_event_repo=gh_event_repo,
                cache=cache_store,
            )

            try:
                job = await orchestrator.sync_github_user(
                    developer_slug=developer_slug,
                    github_username=github_username,
                    profile_adapter=GitHubProfileAdapter(client),
                    contribution_adapter=GitHubContributionAdapter(client),
                    activity_adapter=GitHubActivityAdapter(client),
                    job_id=parsed_job_id,
                    start_date=parsed_start,
                    end_date=parsed_end,
                    include_contributions=include_contributions,
                    include_activity=include_activity,
                    celery_task_id=celery_task_id,
                )
                await session.commit()
                return {
                    "job_id": str(job.id),
                    "status": job.status,
                    "records_processed": job.records_processed,
                }
            except Exception as exc:
                await session.commit()
                logger.warning(
                    "GitHub sync failed for %s (job %s): %s", github_username, job_id, exc
                )
                raise
    finally:
        await client.aclose()
        await task_redis.close()
        await engine.dispose()


async def _execute_leetcode_sync_async(
    *,
    job_id: str,
    developer_slug: str,
    leetcode_username: str,
    limit: int = 20,
    include_profile: bool = True,
    include_submissions: bool = True,
    include_statistics: bool = True,
    session_scope_id: str | None = None,
    celery_task_id: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    engine, session_factory = _build_task_session_factory()
    task_redis = RedisManager()
    cache_store = CacheStore(manager=task_redis)
    client = LeetCodeClient(settings=settings)
    parsed_job_id = UUID(job_id)
    parsed_session_id = UUID(session_scope_id) if session_scope_id else None

    try:
        async with session_factory() as session:
            profile_repo = ProfileRepository(session, session_scope_id=parsed_session_id)
            gh_activity_repo = GitHubActivityRepository(session)
            gh_event_repo = GitHubEventRepository(session)
            lc_sub_repo = LeetCodeSubmissionRepository(session)
            daily_repo = DailyActivityRepository(session)
            sync_repo = SyncJobRepository(session, session_scope_id=parsed_session_id)

            activity_service = ActivityService(
                profile_repo=profile_repo,
                github_activity_repo=gh_activity_repo,
                leetcode_submission_repo=lc_sub_repo,
                daily_activity_repo=daily_repo,
                github_event_repo=gh_event_repo,
                cache=cache_store,
            )
            orchestrator = SyncOrchestrationService(
                profile_repo=profile_repo,
                github_activity_repo=gh_activity_repo,
                leetcode_submission_repo=lc_sub_repo,
                sync_job_repo=sync_repo,
                activity_service=activity_service,
                github_event_repo=gh_event_repo,
                cache=cache_store,
            )

            try:
                job = await orchestrator.sync_leetcode_user(
                    developer_slug=developer_slug,
                    leetcode_username=leetcode_username,
                    profile_adapter=LeetCodeProfileAdapter(client),
                    submission_adapter=LeetCodeSubmissionAdapter(client),
                    statistics_adapter=LeetCodeStatisticsAdapter(client),
                    job_id=parsed_job_id,
                    limit=limit,
                    include_profile=include_profile,
                    include_submissions=include_submissions,
                    include_statistics=include_statistics,
                    celery_task_id=celery_task_id,
                )
                await session.commit()
                return {
                    "job_id": str(job.id),
                    "status": job.status,
                    "records_processed": job.records_processed,
                }
            except Exception as exc:
                await session.commit()
                logger.warning(
                    "LeetCode sync failed for %s (job %s): %s", leetcode_username, job_id, exc
                )
                raise
    finally:
        await client.aclose()
        await task_redis.close()
        await engine.dispose()


@celery_app.task(
    bind=True,
    name="gitlee.tasks.sync_github_user",
    autoretry_for=(ProviderConnectionError, ProviderRateLimitError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
    acks_late=True,
)
def sync_github_user_task(
    self: Any,
    job_id: str,
    developer_slug: str,
    github_username: str,
    start_date_iso: str | None = None,
    end_date_iso: str | None = None,
    include_contributions: bool = True,
    include_activity: bool = True,
    session_scope_id: str | None = None,
) -> dict[str, Any]:
    """Celery task executing asynchronous GitHub synchronization with retry & tracking."""
    return asyncio.run(
        _execute_github_sync_async(
            job_id=job_id,
            developer_slug=developer_slug,
            github_username=github_username,
            start_date_iso=start_date_iso,
            end_date_iso=end_date_iso,
            include_contributions=include_contributions,
            include_activity=include_activity,
            session_scope_id=session_scope_id,
            celery_task_id=getattr(self.request, "id", None),
        )
    )


@celery_app.task(
    bind=True,
    name="gitlee.tasks.sync_leetcode_user",
    autoretry_for=(ProviderConnectionError, ProviderRateLimitError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
    acks_late=True,
)
def sync_leetcode_user_task(
    self: Any,
    job_id: str,
    developer_slug: str,
    leetcode_username: str,
    limit: int = 20,
    include_profile: bool = True,
    include_submissions: bool = True,
    include_statistics: bool = True,
    session_scope_id: str | None = None,
) -> dict[str, Any]:
    """Celery task executing asynchronous LeetCode synchronization with retry & tracking."""
    return asyncio.run(
        _execute_leetcode_sync_async(
            job_id=job_id,
            developer_slug=developer_slug,
            leetcode_username=leetcode_username,
            limit=limit,
            include_profile=include_profile,
            include_submissions=include_submissions,
            include_statistics=include_statistics,
            session_scope_id=session_scope_id,
            celery_task_id=getattr(self.request, "id", None),
        )
    )


async def _execute_activity_rebuild_async(
    *,
    developer_slug: str,
    start_date_iso: str | None = None,
    end_date_iso: str | None = None,
    session_scope_id: str | None = None,
    celery_task_id: str | None = None,
) -> dict[str, Any]:
    engine, session_factory = _build_task_session_factory()
    task_redis = RedisManager()
    cache_store = CacheStore(manager=task_redis)
    parsed_session_id = UUID(session_scope_id) if session_scope_id else None
    parsed_start = date.fromisoformat(start_date_iso) if start_date_iso else None
    parsed_end = date.fromisoformat(end_date_iso) if end_date_iso else None

    try:
        async with session_factory() as session:
            profile_repo = ProfileRepository(session, session_scope_id=parsed_session_id)
            gh_activity_repo = GitHubActivityRepository(session)
            gh_event_repo = GitHubEventRepository(session)
            lc_sub_repo = LeetCodeSubmissionRepository(session)
            daily_repo = DailyActivityRepository(session)

            activity_service = ActivityService(
                profile_repo=profile_repo,
                github_activity_repo=gh_activity_repo,
                leetcode_submission_repo=lc_sub_repo,
                daily_activity_repo=daily_repo,
                github_event_repo=gh_event_repo,
                cache=cache_store,
            )
            result = await activity_service.rebuild_developer_activity(
                developer_slug,
                start_date=parsed_start,
                end_date=parsed_end,
            )
            await session.commit()
            if result is None:
                return {
                    "developer_slug": developer_slug,
                    "status": "not_found",
                    "days_updated": 0,
                    "task_id": celery_task_id,
                }
            return {
                "developer_slug": result.developer_slug,
                "status": result.status,
                "days_updated": result.days_updated,
                "timezone": result.timezone,
                "task_id": celery_task_id,
            }
    finally:
        await task_redis.close()
        await engine.dispose()


@celery_app.task(
    bind=True,
    name="gitlee.tasks.rebuild_developer_activity",
    autoretry_for=(OSError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
    acks_late=True,
)
def rebuild_developer_activity_task(
    self: Any,
    developer_slug: str,
    start_date_iso: str | None = None,
    end_date_iso: str | None = None,
    session_scope_id: str | None = None,
) -> dict[str, Any]:
    """Celery task executing bounded unified daily activity calendar rebuilds."""
    return asyncio.run(
        _execute_activity_rebuild_async(
            developer_slug=developer_slug,
            start_date_iso=start_date_iso,
            end_date_iso=end_date_iso,
            session_scope_id=session_scope_id,
            celery_task_id=getattr(self.request, "id", None),
        )
    )


@celery_app.task(
    bind=True,
    name="gitlee.tasks.sync_provider_stub",
    autoretry_for=(ProviderConnectionError, ProviderRateLimitError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
    acks_late=True,
)
def sync_provider_task(
    self: Any,
    provider: str,
    username: str,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Foundational Celery sync task template enforcing retry and idempotency contracts."""
    bucket = datetime.now(UTC).strftime("%Y%m%d%H")
    resolved_key = idempotency_key or build_sync_idempotency_key(provider, username, bucket)
    return {
        "status": "prepared",
        "provider": provider,
        "username": username,
        "idempotency_key": resolved_key,
        "task_id": getattr(self.request, "id", None),
        "timestamp": datetime.now(UTC).isoformat(),
    }
