from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.db.session import get_db_session
from app.integrations.base import (
    IntegrationError,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderNotFoundError,
    ProviderRateLimitError,
)
from app.integrations.github import GitHubClient, GitHubProfileAdapter
from app.integrations.github.adapters import GitHubProfileAdapterProtocol
from app.integrations.leetcode import (
    LeetCodeClient,
    LeetCodeProfileAdapter,
    LeetCodeStatisticsAdapter,
)
from app.integrations.leetcode.adapters import (
    LeetCodeProfileAdapterProtocol,
    LeetCodeStatisticsAdapterProtocol,
)
from app.models.session import AnonymousSession
from app.repositories.activity import (
    DailyActivityRepository,
    GitHubActivityRepository,
    GitHubEventRepository,
    LeetCodeSubmissionRepository,
)
from app.repositories.exceptions import (
    DuplicateProfileError,
    ProfileNotFoundError,
    ProviderOwnershipConflictError,
    SessionQuotaExceededError,
)
from app.repositories.profile import ProfileRepository
from app.schemas.common import PlatformType
from app.schemas.profile import (
    CreateDeveloperProfileRequest,
    DeveloperProfileResponse,
    LinkProviderAccountRequest,
    UpdateDeveloperProfileRequest,
)
from app.services.activity import ActivityService
from app.services.profile import ProfileService

router = APIRouter(prefix="/profiles", tags=["profiles"])


def get_profile_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> ProfileService:
    """Provide ProfileService scoped strictly to the active anonymous browser session."""
    cache = CacheStore()
    profile_repo = ProfileRepository(session, session_scope_id=current_session.id)
    activity_service = ActivityService(
        profile_repo=profile_repo,
        github_activity_repo=GitHubActivityRepository(session),
        leetcode_submission_repo=LeetCodeSubmissionRepository(session),
        daily_activity_repo=DailyActivityRepository(session),
        github_event_repo=GitHubEventRepository(session),
        cache=cache,
    )
    return ProfileService(
        repository=profile_repo,
        cache=cache,
        activity_service=activity_service,
    )


async def get_github_profile_adapter() -> AsyncIterator[GitHubProfileAdapterProtocol]:
    """Provide a managed GitHubProfileAdapter closing HTTPX connections after request."""
    client = GitHubClient()
    try:
        yield GitHubProfileAdapter(client)
    finally:
        await client.aclose()


async def get_leetcode_adapters() -> AsyncIterator[
    tuple[LeetCodeProfileAdapterProtocol, LeetCodeStatisticsAdapterProtocol]
]:
    """Provide managed LeetCode adapters closing HTTPX connections after request."""
    client = LeetCodeClient()
    try:
        yield LeetCodeProfileAdapter(client), LeetCodeStatisticsAdapter(client)
    finally:
        await client.aclose()


def _raise_provider_http_error(exc: IntegrationError) -> None:
    if isinstance(exc, ProviderNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, ProviderRateLimitError):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        ) from exc
    if isinstance(exc, ProviderAuthenticationError):
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=f"Upstream provider authentication error: {exc}",
        ) from exc
    if isinstance(exc, ProviderConnectionError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="External provider temporarily unavailable",
        ) from exc
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="External provider returned an unexpected response",
    ) from exc


@router.get(
    "",
    response_model=list[DeveloperProfileResponse],
    summary="List developer profiles owned by the active session",
)
async def list_profiles(
    service: ProfileService = Depends(get_profile_service),
) -> list[DeveloperProfileResponse]:
    """Return all Gitlee developer profiles scoped to the current anonymous session."""
    return await service.list_developer_profiles()


@router.post(
    "",
    response_model=DeveloperProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a unified Gitlee developer profile",
)
async def create_profile(
    payload: CreateDeveloperProfileRequest,
    session: AsyncSession = Depends(get_db_session),
    service: ProfileService = Depends(get_profile_service),
) -> DeveloperProfileResponse:
    """Create a Gitlee developer identity independent of provider usernames."""
    try:
        created = await service.create_developer_profile(
            display_name=payload.display_name,
            slug=payload.slug,
            timezone_name=payload.timezone,
            avatar_url=payload.avatar_url,
            bio=payload.bio,
        )
        await session.commit()
        return created
    except DuplicateProfileError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SessionQuotaExceededError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc


@router.get(
    "/lookup/{provider}/{username}",
    response_model=DeveloperProfileResponse,
    summary="Resolve a provider username to its Gitlee developer profile",
)
async def lookup_profile_by_provider(
    provider: PlatformType,
    username: str,
    service: ProfileService = Depends(get_profile_service),
) -> DeveloperProfileResponse:
    """Resolve a linked GitHub or LeetCode username to its Gitlee profile."""
    profile = await service.get_developer_by_provider(provider, username)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No Gitlee profile linked to {provider} account '{username}'",
        )
    return profile


@router.get(
    "/{slug}",
    response_model=DeveloperProfileResponse,
    summary="Retrieve unified developer profile",
)
async def get_profile(
    slug: str,
    service: ProfileService = Depends(get_profile_service),
) -> DeveloperProfileResponse:
    """Return a persisted Gitlee developer profile by slug."""
    profile = await service.get_developer_profile_by_slug(slug)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Developer profile '{slug}' not found",
        )
    return profile


@router.patch(
    "/{slug}",
    response_model=DeveloperProfileResponse,
    summary="Update developer profile metadata",
)
async def update_profile(
    slug: str,
    payload: UpdateDeveloperProfileRequest,
    session: AsyncSession = Depends(get_db_session),
    service: ProfileService = Depends(get_profile_service),
) -> DeveloperProfileResponse:
    """Update mutable Gitlee developer profile fields."""
    try:
        updated = await service.update_developer_profile(
            slug,
            display_name=payload.display_name,
            timezone_name=payload.timezone,
            avatar_url=payload.avatar_url,
            bio=payload.bio,
            fields_set=set(payload.model_fields_set),
        )
        await session.commit()
        return updated
    except ProfileNotFoundError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{slug}/github",
    response_model=DeveloperProfileResponse,
    summary="Link a public GitHub username to a developer profile",
)
async def link_github(
    slug: str,
    payload: LinkProviderAccountRequest,
    session: AsyncSession = Depends(get_db_session),
    service: ProfileService = Depends(get_profile_service),
    adapter: GitHubProfileAdapterProtocol = Depends(get_github_profile_adapter),
) -> DeveloperProfileResponse:
    """Link a GitHub username to a Gitlee profile (non-OAuth public claim)."""
    try:
        updated = await service.link_github_account(slug, payload.username, adapter)
        await session.commit()
        return updated
    except ProfileNotFoundError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProviderOwnershipConflictError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SessionQuotaExceededError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except IntegrationError as exc:
        await session.rollback()
        _raise_provider_http_error(exc)
        raise  # pragma: no cover


@router.post(
    "/{slug}/leetcode",
    response_model=DeveloperProfileResponse,
    summary="Link a public LeetCode username to a developer profile",
)
async def link_leetcode(
    slug: str,
    payload: LinkProviderAccountRequest,
    session: AsyncSession = Depends(get_db_session),
    service: ProfileService = Depends(get_profile_service),
    adapters: tuple[LeetCodeProfileAdapterProtocol, LeetCodeStatisticsAdapterProtocol] = Depends(
        get_leetcode_adapters
    ),
) -> DeveloperProfileResponse:
    """Link a LeetCode username to a Gitlee profile (non-OAuth public claim)."""
    profile_adapter, stats_adapter = adapters
    try:
        updated = await service.link_leetcode_account(
            slug,
            payload.username,
            profile_adapter=profile_adapter,
            statistics_adapter=stats_adapter,
        )
        await session.commit()
        return updated
    except ProfileNotFoundError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProviderOwnershipConflictError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SessionQuotaExceededError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except IntegrationError as exc:
        await session.rollback()
        _raise_provider_http_error(exc)
        raise  # pragma: no cover


@router.delete(
    "/{slug}/github",
    response_model=DeveloperProfileResponse,
    summary="Unlink GitHub account while preserving historical data",
)
async def unlink_github(
    slug: str,
    session: AsyncSession = Depends(get_db_session),
    service: ProfileService = Depends(get_profile_service),
) -> DeveloperProfileResponse:
    """Detach the linked GitHub account from a Gitlee developer profile."""
    try:
        updated = await service.unlink_github_account(slug)
        await session.commit()
        return updated
    except ProfileNotFoundError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete(
    "/{slug}/leetcode",
    response_model=DeveloperProfileResponse,
    summary="Unlink LeetCode account while preserving historical data",
)
async def unlink_leetcode(
    slug: str,
    session: AsyncSession = Depends(get_db_session),
    service: ProfileService = Depends(get_profile_service),
) -> DeveloperProfileResponse:
    """Detach the linked LeetCode account from a Gitlee developer profile."""
    try:
        updated = await service.unlink_leetcode_account(slug)
        await session.commit()
        return updated
    except ProfileNotFoundError as exc:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
