from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.core.config import get_settings
from app.core.rate_limit import check_rate_limit, raise_rate_limit_exceeded
from app.db.session import get_db_session
from app.models.session import AnonymousSession
from app.models.sync_job import SyncJob
from app.repositories.profile import ProfileRepository
from app.repositories.sync_job import SyncJobRepository
from app.schemas.sync import SyncGitHubRequest, SyncJobResponse, SyncLeetCodeRequest
from app.tasks.jobs.sync import (
    build_sync_idempotency_key,
    sync_github_user_task,
    sync_leetcode_user_task,
)

router = APIRouter(prefix="/sync", tags=["sync"])


def _to_sync_job_response(job: SyncJob) -> SyncJobResponse:
    return SyncJobResponse(
        id=job.id,
        developer_profile_id=job.developer_profile_id,
        provider=job.provider,
        status=job.status,
        idempotency_key=job.idempotency_key,
        celery_task_id=job.celery_task_id,
        window_start=job.window_start,
        window_end=job.window_end,
        started_at=job.started_at,
        completed_at=job.completed_at,
        attempts=job.attempts,
        records_processed=job.records_processed,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def get_github_sync_dispatcher() -> Callable[..., str | None]:
    """Return a callable dispatching the Celery GitHub sync task and returning task ID."""

    def _dispatch(**kwargs: object) -> str | None:
        async_result = sync_github_user_task.delay(**kwargs)
        return getattr(async_result, "id", None)

    return _dispatch


def get_leetcode_sync_dispatcher() -> Callable[..., str | None]:
    """Return a callable dispatching the Celery LeetCode sync task and returning task ID."""

    def _dispatch(**kwargs: object) -> str | None:
        async_result = sync_leetcode_user_task.delay(**kwargs)
        return getattr(async_result, "id", None)

    return _dispatch


@router.post(
    "/github/{username}",
    response_model=SyncJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger asynchronous GitHub synchronization",
)
async def trigger_github_sync(
    username: str,
    payload: SyncGitHubRequest | None = Body(default=None),
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
    dispatcher: Callable[..., str | None] = Depends(get_github_sync_dispatcher),
) -> SyncJobResponse:
    """Create an idempotent SyncJob scoped to active session and enqueue background sync."""
    cleaned_username = username.strip()
    if not cleaned_username:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="username must not be empty",
        )

    opts = payload or SyncGitHubRequest()
    if (
        opts.start_date is not None
        and opts.end_date is not None
        and opts.start_date > opts.end_date
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date",
        )

    settings = get_settings()
    sync_rate = await check_rate_limit(
        scope="sync",
        identifier=str(current_session.id),
        limit=settings.gitlee_sync_rate_limit_per_minute,
        enabled=settings.gitlee_api_rate_limit_enabled,
    )
    if not sync_rate.allowed:
        raise_rate_limit_exceeded(
            sync_rate,
            "Provider sync rate limit exceeded for current session. Please retry shortly.",
        )

    profile_repo = ProfileRepository(session, session_scope_id=current_session.id)
    sync_repo = SyncJobRepository(session, session_scope_id=current_session.id)

    if opts.developer_slug:
        developer_slug = opts.developer_slug.lower()
        existing = await profile_repo.get_by_slug(developer_slug)
        if existing is None:
            if await profile_repo.count_for_session() >= settings.gitlee_session_max_profiles:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        "Session profile quota reached "
                        f"(max {settings.gitlee_session_max_profiles})."
                    ),
                )
            profile = await profile_repo.create_profile(
                slug=developer_slug, display_name=developer_slug
            )
        else:
            profile = existing
    else:
        linked_dev = await profile_repo.get_developer_by_github_username(cleaned_username)
        if linked_dev is not None and hasattr(linked_dev, "slug"):
            profile = linked_dev
            developer_slug = linked_dev.slug
        else:
            developer_slug = cleaned_username.lower()
            existing = await profile_repo.get_by_slug(developer_slug)
            if existing is None:
                if await profile_repo.count_for_session() >= settings.gitlee_session_max_profiles:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=(
                            "Session profile quota reached "
                            f"(max {settings.gitlee_session_max_profiles})."
                        ),
                    )
                profile = await profile_repo.create_profile(
                    slug=developer_slug, display_name=developer_slug
                )
            else:
                profile = existing

    if opts.force:
        idempotency_key = build_sync_idempotency_key("github", cleaned_username, uuid4().hex[:12])
    else:
        bucket = datetime.now(UTC).strftime("%Y%m%d%H")
        start_tag = opts.start_date.isoformat() if opts.start_date else "default"
        end_tag = opts.end_date.isoformat() if opts.end_date else "default"
        scope = (
            f"{current_session.id}:{bucket}:{start_tag}:{end_tag}"
            f":c{int(opts.include_contributions)}:a{int(opts.include_activity)}"
        )
        idempotency_key = build_sync_idempotency_key("github", cleaned_username, scope)

    job = await sync_repo.create_job(
        developer_profile_id=profile.id,
        provider="github",
        idempotency_key=idempotency_key,
        window_start=(
            datetime.combine(opts.start_date, datetime.min.time(), tzinfo=UTC)
            if opts.start_date
            else None
        ),
        window_end=(
            datetime.combine(opts.end_date, datetime.max.time(), tzinfo=UTC)
            if opts.end_date
            else datetime.now(UTC)
        ),
    )
    await session.commit()

    if job.status == "pending" and job.celery_task_id is None:
        task_id = dispatcher(
            job_id=str(job.id),
            developer_slug=developer_slug,
            github_username=cleaned_username,
            start_date_iso=opts.start_date.isoformat() if opts.start_date else None,
            end_date_iso=opts.end_date.isoformat() if opts.end_date else None,
            include_contributions=opts.include_contributions,
            include_activity=opts.include_activity,
            session_scope_id=str(current_session.id),
        )
        job.celery_task_id = task_id
        await session.commit()
        await session.refresh(job)

    return _to_sync_job_response(job)


@router.post(
    "/leetcode/{username}",
    response_model=SyncJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger asynchronous LeetCode synchronization",
)
async def trigger_leetcode_sync(
    username: str,
    payload: SyncLeetCodeRequest | None = Body(default=None),
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
    dispatcher: Callable[..., str | None] = Depends(get_leetcode_sync_dispatcher),
) -> SyncJobResponse:
    """Create an idempotent SyncJob scoped to active session and enqueue background sync."""
    cleaned_username = username.strip()
    if not cleaned_username:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="username must not be empty",
        )

    opts = payload or SyncLeetCodeRequest()
    if not (opts.include_profile or opts.include_submissions or opts.include_statistics):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "At least one of include_profile, include_submissions, "
                "or include_statistics must be true"
            ),
        )

    settings = get_settings()
    sync_rate = await check_rate_limit(
        scope="sync",
        identifier=str(current_session.id),
        limit=settings.gitlee_sync_rate_limit_per_minute,
        enabled=settings.gitlee_api_rate_limit_enabled,
    )
    if not sync_rate.allowed:
        raise_rate_limit_exceeded(
            sync_rate,
            "Provider sync rate limit exceeded for current session. Please retry shortly.",
        )

    profile_repo = ProfileRepository(session, session_scope_id=current_session.id)
    sync_repo = SyncJobRepository(session, session_scope_id=current_session.id)

    if opts.developer_slug:
        developer_slug = opts.developer_slug.lower()
        existing = await profile_repo.get_by_slug(developer_slug)
        if existing is None:
            if await profile_repo.count_for_session() >= settings.gitlee_session_max_profiles:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        "Session profile quota reached "
                        f"(max {settings.gitlee_session_max_profiles})."
                    ),
                )
            profile = await profile_repo.create_profile(
                slug=developer_slug, display_name=developer_slug
            )
        else:
            profile = existing
    else:
        linked_dev = await profile_repo.get_developer_by_leetcode_username(cleaned_username)
        if linked_dev is not None and hasattr(linked_dev, "slug"):
            profile = linked_dev
            developer_slug = linked_dev.slug
        else:
            developer_slug = cleaned_username.lower()
            existing = await profile_repo.get_by_slug(developer_slug)
            if existing is None:
                if await profile_repo.count_for_session() >= settings.gitlee_session_max_profiles:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=(
                            "Session profile quota reached "
                            f"(max {settings.gitlee_session_max_profiles})."
                        ),
                    )
                profile = await profile_repo.create_profile(
                    slug=developer_slug, display_name=developer_slug
                )
            else:
                profile = existing

    if opts.force:
        idempotency_key = build_sync_idempotency_key(
            "leetcode", cleaned_username, uuid4().hex[:12]
        )
    else:
        bucket = datetime.now(UTC).strftime("%Y%m%d%H")
        scope = (
            f"{current_session.id}:{bucket}:l{opts.limit}"
            f":p{int(opts.include_profile)}:s{int(opts.include_submissions)}"
            f":t{int(opts.include_statistics)}"
        )
        idempotency_key = build_sync_idempotency_key("leetcode", cleaned_username, scope)

    job = await sync_repo.create_job(
        developer_profile_id=profile.id,
        provider="leetcode",
        idempotency_key=idempotency_key,
        window_end=datetime.now(UTC),
    )
    await session.commit()

    if job.status == "pending" and job.celery_task_id is None:
        task_id = dispatcher(
            job_id=str(job.id),
            developer_slug=developer_slug,
            leetcode_username=cleaned_username,
            limit=opts.limit,
            include_profile=opts.include_profile,
            include_submissions=opts.include_submissions,
            include_statistics=opts.include_statistics,
            session_scope_id=str(current_session.id),
        )
        job.celery_task_id = task_id
        await session.commit()
        await session.refresh(job)

    return _to_sync_job_response(job)


@router.get(
    "/{job_id}",
    response_model=SyncJobResponse,
    summary="Retrieve synchronization job status",
)
async def get_sync_job_status(
    job_id: UUID,
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> SyncJobResponse:
    """Return status and metrics for a background synchronization job in active session."""
    job = await SyncJobRepository(session, session_scope_id=current_session.id).get_by_id(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sync job '{job_id}' not found",
        )
    return _to_sync_job_response(job)
