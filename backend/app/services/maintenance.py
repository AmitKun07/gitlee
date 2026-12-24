from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.cache.store import CacheStore
from app.intelligence import IntelligenceService
from app.models.profile import DeveloperProfile
from app.models.session import AnonymousSession
from app.repositories.activity import (
    DailyActivityRepository,
    GitHubActivityRepository,
    GitHubEventRepository,
    LeetCodeSubmissionRepository,
)
from app.repositories.analytics import AnalyticsRepository
from app.repositories.profile import ProfileRepository
from app.repositories.session import AnonymousSessionRepository
from app.repositories.sync_job import SyncJobRepository
from app.services.activity import ActivityService
from app.services.analytics import AnalyticsService
from app.tasks.jobs.sync import (
    build_sync_idempotency_key,
    sync_github_user_task,
    sync_leetcode_user_task,
)


async def _list_active_linked_profiles(
    session: AsyncSession, *, limit: int
) -> list[DeveloperProfile]:
    now = datetime.now(UTC)
    stmt = (
        select(DeveloperProfile)
        .outerjoin(
            AnonymousSession,
            DeveloperProfile.anonymous_session_id == AnonymousSession.id,
        )
        .where(
            or_(
                DeveloperProfile.anonymous_session_id.is_(None),
                (
                    AnonymousSession.revoked_at.is_(None)
                    & (AnonymousSession.expires_at > now)
                ),
            )
        )
        .options(
            selectinload(DeveloperProfile.github_profile),
            selectinload(DeveloperProfile.leetcode_profile),
        )
        .order_by(DeveloperProfile.updated_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def run_cleanup_expired_sessions(session: AsyncSession) -> dict[str, Any]:
    """Purge expired/revoked anonymous browser sessions."""
    repo = AnonymousSessionRepository(session)
    purged = await repo.purge_expired_or_revoked()
    await session.commit()
    return {"status": "ok", "purged_sessions": purged}


async def run_enqueue_tracked_syncs(
    session: AsyncSession,
    *,
    provider: Literal["all", "github", "leetcode"] = "all",
    limit: int = 20,
    github_dispatcher: Callable[..., str | None] | None = None,
    leetcode_dispatcher: Callable[..., str | None] | None = None,
) -> dict[str, Any]:
    """Queue idempotent periodic GitHub and LeetCode sync jobs for active profiles."""
    gh_dispatch = github_dispatcher or (
        lambda **kw: getattr(sync_github_user_task.delay(**kw), "id", None)
    )
    lc_dispatch = leetcode_dispatcher or (
        lambda **kw: getattr(sync_leetcode_user_task.delay(**kw), "id", None)
    )

    profiles = await _list_active_linked_profiles(session, limit=limit)
    now = datetime.now(UTC)
    bucket = f"{now.strftime('%Y%m%d')}-b{now.hour // 6}"

    queued_github = 0
    queued_leetcode = 0
    skipped_existing = 0

    for profile in profiles:
        sid = profile.anonymous_session_id
        sync_repo = SyncJobRepository(session, session_scope_id=sid)
        scope_prefix = str(sid) if sid else "legacy"

        if provider in ("all", "github") and profile.github_profile is not None:
            gh_user = profile.github_profile.username
            idem = build_sync_idempotency_key("github", gh_user, f"{scope_prefix}:{bucket}:cron")
            job = await sync_repo.create_job(
                developer_profile_id=profile.id,
                provider="github",
                idempotency_key=idem,
                window_end=now,
            )
            if job.status == "pending" and job.celery_task_id is None:
                job.celery_task_id = gh_dispatch(
                    job_id=str(job.id),
                    developer_slug=profile.slug,
                    github_username=gh_user,
                    include_contributions=True,
                    include_activity=True,
                    session_scope_id=str(sid) if sid else None,
                )
                queued_github += 1
            else:
                skipped_existing += 1

        if provider in ("all", "leetcode") and profile.leetcode_profile is not None:
            lc_user = profile.leetcode_profile.username
            idem = build_sync_idempotency_key("leetcode", lc_user, f"{scope_prefix}:{bucket}:cron")
            job = await sync_repo.create_job(
                developer_profile_id=profile.id,
                provider="leetcode",
                idempotency_key=idem,
                window_end=now,
            )
            if job.status == "pending" and job.celery_task_id is None:
                job.celery_task_id = lc_dispatch(
                    job_id=str(job.id),
                    developer_slug=profile.slug,
                    leetcode_username=lc_user,
                    limit=20,
                    include_profile=True,
                    include_submissions=True,
                    include_statistics=True,
                    session_scope_id=str(sid) if sid else None,
                )
                queued_leetcode += 1
            else:
                skipped_existing += 1

    await session.commit()
    return {
        "status": "ok",
        "profiles_scanned": len(profiles),
        "queued_github": queued_github,
        "queued_leetcode": queued_leetcode,
        "skipped_existing": skipped_existing,
    }


async def run_refresh_periodic_analytics(
    session: AsyncSession,
    *,
    limit: int = 20,
    cache: CacheStore | None = None,
) -> dict[str, Any]:
    """Rebuild daily calendars and warm analytics/intelligence caches safely."""
    profiles = await _list_active_linked_profiles(session, limit=limit)
    resolved_cache = cache if cache is not None else CacheStore()
    refreshed = 0

    for profile in profiles:
        if profile.github_profile is None and profile.leetcode_profile is None:
            continue
        sid = profile.anonymous_session_id
        profile_repo = ProfileRepository(session, session_scope_id=sid)
        activity_svc = ActivityService(
            profile_repo=profile_repo,
            github_activity_repo=GitHubActivityRepository(session),
            leetcode_submission_repo=LeetCodeSubmissionRepository(session),
            daily_activity_repo=DailyActivityRepository(session),
            github_event_repo=GitHubEventRepository(session),
            cache=resolved_cache,
        )
        await activity_svc.rebuild_developer_activity_by_id(profile.id)

        analytics_repo = AnalyticsRepository(session, session_scope_id=sid)
        analytics_svc = AnalyticsService(repository=analytics_repo, cache=resolved_cache)
        intel_svc = IntelligenceService(
            repository=analytics_repo,
            analytics_service=analytics_svc,
            cache=resolved_cache,
        )
        await analytics_svc.get_overview(profile.slug)
        await intel_svc.get_insights(profile.slug)
        refreshed += 1

    await session.commit()
    return {
        "status": "ok",
        "profiles_scanned": len(profiles),
        "refreshed_profiles": refreshed,
    }
