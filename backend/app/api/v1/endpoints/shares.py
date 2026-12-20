from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.intelligence import IntelligenceService
from app.models.session import AnonymousSession
from app.repositories.activity import (
    DailyActivityRepository,
    GitHubActivityRepository,
    GitHubEventRepository,
    LeetCodeSubmissionRepository,
)
from app.repositories.analytics import AnalyticsRepository
from app.repositories.exceptions import ProfileNotFoundError
from app.repositories.profile import ProfileRepository
from app.repositories.share import PublicShareRepository
from app.schemas.share import (
    PublicDeveloperProfileResponse,
    PublishShareRequest,
    ReportFormat,
    ShareSettingsResponse,
)
from app.services.activity import ActivityService
from app.services.analytics import AnalyticsService
from app.services.profile import ProfileService
from app.services.report import ReportService, render_report_bytes
from app.services.share import ShareService

profile_share_router = APIRouter(prefix="/profiles", tags=["sharing", "exports"])
public_share_router = APIRouter(prefix="/public/profiles", tags=["public-sharing"])


def _build_activity_service(
    session: AsyncSession, profile_repo: ProfileRepository, cache: CacheStore
) -> ActivityService:
    return ActivityService(
        profile_repo=profile_repo,
        github_activity_repo=GitHubActivityRepository(session),
        leetcode_submission_repo=LeetCodeSubmissionRepository(session),
        daily_activity_repo=DailyActivityRepository(session),
        github_event_repo=GitHubEventRepository(session),
        cache=cache,
    )


def get_share_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> ShareService:
    cache = CacheStore()
    profile_repo = ProfileRepository(session, session_scope_id=current_session.id)
    activity_service = _build_activity_service(session, profile_repo, cache)
    return ShareService(
        share_repo=PublicShareRepository(session, session_scope_id=current_session.id),
        profile_repo=profile_repo,
        activity_service=activity_service,
        cache=cache,
        session_scope_id=current_session.id,
    )


def get_public_share_service(session: AsyncSession = Depends(get_db_session)) -> ShareService:
    cache = CacheStore()
    profile_repo = ProfileRepository(session)
    activity_service = _build_activity_service(session, profile_repo, cache)
    return ShareService(
        share_repo=PublicShareRepository(session),
        profile_repo=profile_repo,
        activity_service=activity_service,
        cache=cache,
    )


def get_report_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> ReportService:
    cache = CacheStore()
    profile_repo = ProfileRepository(session, session_scope_id=current_session.id)
    activity_service = _build_activity_service(session, profile_repo, cache)
    profile_service = ProfileService(
        repository=profile_repo, cache=cache, activity_service=activity_service
    )
    analytics_repo = AnalyticsRepository(session, session_scope_id=current_session.id)
    analytics_service = AnalyticsService(repository=analytics_repo, cache=cache)
    intel_service = IntelligenceService(
        repository=analytics_repo, analytics_service=analytics_service, cache=cache
    )
    return ReportService(
        profile_service=profile_service,
        activity_service=activity_service,
        analytics_service=analytics_service,
        intelligence_service=intel_service,
    )


@profile_share_router.get(
    "/{slug}/share",
    response_model=ShareSettingsResponse,
    summary="View public share configuration for a session-owned profile",
)
async def get_profile_share_settings(
    slug: str,
    service: ShareService = Depends(get_share_service),
) -> ShareSettingsResponse:
    try:
        return await service.get_share_settings(slug)
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@profile_share_router.put(
    "/{slug}/share",
    response_model=ShareSettingsResponse,
    summary="Publish or update opt-in public profile sharing",
)
async def publish_or_update_profile_share(
    slug: str,
    payload: PublishShareRequest,
    session: AsyncSession = Depends(get_db_session),
    service: ShareService = Depends(get_share_service),
) -> ShareSettingsResponse:
    try:
        res = await service.publish_or_update(slug, payload.visible_sections)
        await session.commit()
        return res
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@profile_share_router.post(
    "/{slug}/share/regenerate",
    response_model=ShareSettingsResponse,
    summary="Rotate the unpredictable public share token and invalidate prior URL",
)
async def regenerate_profile_share_token(
    slug: str,
    session: AsyncSession = Depends(get_db_session),
    service: ShareService = Depends(get_share_service),
) -> ShareSettingsResponse:
    try:
        res = await service.regenerate_token(slug)
        await session.commit()
        return res
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@profile_share_router.delete(
    "/{slug}/share",
    response_model=ShareSettingsResponse,
    summary="Revoke public profile share access immediately",
)
async def revoke_profile_share(
    slug: str,
    session: AsyncSession = Depends(get_db_session),
    service: ShareService = Depends(get_share_service),
) -> ShareSettingsResponse:
    try:
        res = await service.revoke_share(slug)
        await session.commit()
        return res
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@profile_share_router.get(
    "/{slug}/export",
    summary="Export session-owned developer intelligence report (json, csv, pdf)",
    response_class=Response,
)
async def export_session_developer_report(
    slug: str,
    format: ReportFormat = Query(default="json"),
    service: ReportService = Depends(get_report_service),
) -> Response:
    try:
        report = await service.build_session_report(slug)
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    content, media_type, ext = render_report_bytes(report, format)
    safe_slug = "".join(ch for ch in slug.lower() if ch.isalnum() or ch == "-") or "developer"
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="gitlee-{safe_slug}-report.{ext}"',
            "Cache-Control": "no-store",
        },
    )


@public_share_router.get(
    "/{share_token}",
    response_model=PublicDeveloperProfileResponse,
    summary="Retrieve explicitly published public developer profile projection",
)
async def get_public_shared_profile(
    share_token: str,
    session: AsyncSession = Depends(get_db_session),
    service: ShareService = Depends(get_public_share_service),
) -> PublicDeveloperProfileResponse:
    public_profile = await service.get_public_profile(share_token, db_session=session)
    if public_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Public profile share not found or revoked.",
        )
    return public_profile


@public_share_router.get(
    "/{share_token}/export",
    summary="Export strictly published sections of a public developer profile",
    response_class=Response,
)
async def export_public_shared_report(
    share_token: str,
    format: ReportFormat = Query(default="json"),
    session: AsyncSession = Depends(get_db_session),
    service: ShareService = Depends(get_public_share_service),
) -> Response:
    public_profile = await service.get_public_profile(share_token, db_session=session)
    if public_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Public profile share not found or revoked.",
        )
    report = ReportService.build_public_report(public_profile)
    content, media_type, ext = render_report_bytes(report, format)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="gitlee-public-report.{ext}"',
            "Cache-Control": "no-store",
        },
    )
