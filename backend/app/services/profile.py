import re
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore
from app.core.config import Settings, get_settings
from app.integrations.github.adapters import GitHubProfileAdapterProtocol
from app.integrations.leetcode.adapters import (
    LeetCodeProfileAdapterProtocol,
    LeetCodeStatisticsAdapterProtocol,
)
from app.models.github import GitHubProfile
from app.models.leetcode import LeetCodeProfile
from app.models.profile import DeveloperProfile
from app.repositories.exceptions import (
    ProfileNotFoundError,
    ProviderOwnershipConflictError,
    SessionQuotaExceededError,
)
from app.repositories.interfaces import ProfileRepositoryProtocol
from app.schemas.common import LeetCodeStatsRecord, PlatformType
from app.schemas.profile import (
    DeveloperProfileResponse,
    GitHubProfileResponse,
    LeetCodeProfileResponse,
    LeetCodeStatisticsResponse,
)

if TYPE_CHECKING:
    from app.services.activity import ActivityService


def _to_github_profile_response(gh: GitHubProfile) -> GitHubProfileResponse:
    return GitHubProfileResponse(
        id=gh.id,
        username=gh.username,
        display_name=gh.display_name,
        avatar_url=gh.avatar_url,
        bio=gh.bio,
        profile_url=gh.profile_url,
        public_repos=gh.public_repos,
        followers=gh.followers,
        following=gh.following,
        last_synced_at=gh.last_synced_at,
    )


def _to_leetcode_profile_response(lc: LeetCodeProfile) -> LeetCodeProfileResponse:
    return LeetCodeProfileResponse(
        id=lc.id,
        username=lc.username,
        display_name=lc.display_name,
        avatar_url=lc.avatar_url,
        bio=lc.bio,
        country=lc.country,
        github_url=lc.github_url,
        profile_url=lc.profile_url,
        ranking=lc.ranking,
        total_solved=lc.total_solved,
        easy_solved=lc.easy_solved,
        medium_solved=lc.medium_solved,
        hard_solved=lc.hard_solved,
        accepted_submissions=lc.accepted_submissions,
        total_submissions=lc.total_submissions,
        acceptance_rate=lc.acceptance_rate,
        last_synced_at=lc.last_synced_at,
    )


def _to_developer_profile_response(profile: DeveloperProfile) -> DeveloperProfileResponse:
    gh = (
        _to_github_profile_response(profile.github_profile)
        if profile.github_profile is not None
        else None
    )
    lc = (
        _to_leetcode_profile_response(profile.leetcode_profile)
        if profile.leetcode_profile is not None
        else None
    )
    return DeveloperProfileResponse(
        id=profile.id,
        slug=profile.slug,
        display_name=profile.display_name,
        timezone=profile.timezone,
        avatar_url=profile.avatar_url,
        bio=profile.bio,
        github_connected=gh is not None,
        leetcode_connected=lc is not None,
        github_profile=gh,
        leetcode_profile=lc,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def slugify_display_name(display_name: str) -> str:
    """Convert a display name into a URL-safe lowercase kebab-case base slug."""
    base = re.sub(r"[^a-z0-9]+", "-", display_name.strip().lower()).strip("-")
    return (base or "developer")[:80]


class ProfileService:
    """Business service for unified developer profiles and provider account linking."""

    def __init__(
        self,
        repository: ProfileRepositoryProtocol,
        cache: CacheStore | None = None,
        ttl: CacheTTL | None = None,
        activity_service: "ActivityService | None" = None,
        settings: Settings | None = None,
    ) -> None:
        self._repository = repository
        self._cache = cache
        self._ttl = ttl or CacheTTL()
        self._activity_service = activity_service
        self._settings = settings or get_settings()

    def _session_id(self) -> UUID | None:
        val = getattr(self._repository, "session_scope_id", None)
        return val if isinstance(val, UUID) else None

    async def _invalidate_profile_caches(
        self,
        profile: DeveloperProfile,
        *,
        extra_github_username: str | None = None,
        extra_leetcode_username: str | None = None,
    ) -> None:
        if self._cache is None:
            return
        sid = self._session_id()
        await self._cache.delete(CacheKeys.developer_profile(profile.slug, session_id=sid))
        await self._cache.delete(CacheKeys.developer_profile_by_id(profile.id, session_id=sid))
        if profile.github_profile is not None:
            await self._cache.delete(
                CacheKeys.profile_lookup("github", profile.github_profile.username, session_id=sid)
            )
        if profile.leetcode_profile is not None:
            await self._cache.delete(
                CacheKeys.profile_lookup(
                    "leetcode", profile.leetcode_profile.username, session_id=sid
                )
            )
        if extra_github_username:
            await self._cache.delete(
                CacheKeys.profile_lookup("github", extra_github_username, session_id=sid)
            )
        if extra_leetcode_username:
            await self._cache.delete(
                CacheKeys.profile_lookup("leetcode", extra_leetcode_username, session_id=sid)
            )
        for pattern in CacheKeys.comparison_patterns(profile.slug, session_id=sid):
            await self._cache.delete_pattern(pattern)
        await self._cache.delete_pattern(CacheKeys.analytics_pattern(profile.slug, session_id=sid))
        await self._cache.delete_pattern(
            CacheKeys.intelligence_pattern(profile.slug, session_id=sid)
        )
        await self._cache.delete_pattern(CacheKeys.ai_pattern(profile.slug, session_id=sid))

    async def _generate_unique_slug(self, display_name: str) -> str:
        base = slugify_display_name(display_name)
        if await self._repository.get_by_slug(base) is None:
            return base
        for idx in range(2, 51):
            candidate = f"{base}-{idx}"
            if await self._repository.get_by_slug(candidate) is None:
                return candidate
        return f"{base}-{uuid4().hex[:8]}"

    async def list_developer_profiles(self) -> list[DeveloperProfileResponse]:
        """List all developer profiles owned by the active browser session."""
        rows = await self._repository.list_for_session()
        return [_to_developer_profile_response(row) for row in rows]

    async def create_developer_profile(
        self,
        *,
        display_name: str,
        slug: str | None = None,
        timezone_name: str = "UTC",
        avatar_url: str | None = None,
        bio: str | None = None,
    ) -> DeveloperProfileResponse:
        """Create a unified Gitlee developer profile with collision-safe slug handling."""
        sid = self._session_id()
        if sid is not None:
            existing_count = await self._repository.count_for_session()
            if existing_count >= self._settings.gitlee_session_max_profiles:
                raise SessionQuotaExceededError(
                    "Session profile quota reached "
                    f"(max {self._settings.gitlee_session_max_profiles})."
                )
        resolved_slug = slug.lower() if slug else await self._generate_unique_slug(display_name)
        profile = await self._repository.create_profile(
            slug=resolved_slug,
            display_name=display_name,
            timezone_name=timezone_name,
            avatar_url=avatar_url,
            bio=bio,
        )
        await self._invalidate_profile_caches(profile)
        return _to_developer_profile_response(profile)

    async def get_developer_profile(self, slug: str) -> DeveloperProfileResponse | None:
        """Retrieve an aggregated DeveloperProfile by slug."""
        return await self.get_developer_profile_by_slug(slug)

    async def get_developer_profile_by_slug(self, slug: str) -> DeveloperProfileResponse | None:
        """Retrieve an aggregated DeveloperProfile by slug, using Redis cache when configured."""
        cache_key = CacheKeys.developer_profile(slug, session_id=self._session_id())
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return DeveloperProfileResponse.model_validate(cached)

        profile = await self._repository.get_by_slug(slug)
        if profile is None:
            return None

        response = _to_developer_profile_response(profile)
        if self._cache is not None:
            await self._cache.set_json(
                cache_key,
                response.model_dump(mode="json"),
                ttl_seconds=self._ttl.profile_seconds,
            )
        return response

    async def get_developer_profile_by_id(
        self, profile_id: UUID
    ) -> DeveloperProfileResponse | None:
        """Retrieve an aggregated DeveloperProfile by UUID, using Redis cache."""
        cache_key = CacheKeys.developer_profile_by_id(profile_id, session_id=self._session_id())
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return DeveloperProfileResponse.model_validate(cached)

        profile = await self._repository.get_by_id(profile_id)
        if profile is None:
            return None

        response = _to_developer_profile_response(profile)
        if self._cache is not None:
            await self._cache.set_json(
                cache_key,
                response.model_dump(mode="json"),
                ttl_seconds=self._ttl.profile_seconds,
            )
        return response

    async def get_developer_by_provider(
        self, provider: PlatformType, username: str
    ) -> DeveloperProfileResponse | None:
        """Resolve a linked GitHub or LeetCode username to its Gitlee DeveloperProfile."""
        cache_key = CacheKeys.profile_lookup(provider, username, session_id=self._session_id())
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return DeveloperProfileResponse.model_validate(cached)

        if provider == "github":
            profile = await self._repository.get_developer_by_github_username(username)
        else:
            profile = await self._repository.get_developer_by_leetcode_username(username)

        if profile is None:
            return None

        response = _to_developer_profile_response(profile)
        if self._cache is not None:
            await self._cache.set_json(
                cache_key,
                response.model_dump(mode="json"),
                ttl_seconds=self._ttl.profile_seconds,
            )
        return response

    async def update_developer_profile(
        self,
        slug: str,
        *,
        display_name: str | None = None,
        timezone_name: str | None = None,
        avatar_url: str | None = None,
        bio: str | None = None,
        fields_set: set[str] | None = None,
    ) -> DeveloperProfileResponse:
        """Update mutable DeveloperProfile metadata fields and invalidate caches."""
        profile = await self._repository.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")

        previous_timezone = profile.timezone
        updated = await self._repository.update_profile(
            profile,
            display_name=display_name,
            timezone_name=timezone_name,
            avatar_url=avatar_url,
            bio=bio,
            fields_set=fields_set,
        )
        await self._invalidate_profile_caches(updated)
        if self._activity_service is not None:
            if updated.timezone != previous_timezone:
                await self._activity_service.rebuild_developer_activity(updated.slug)
            else:
                await self._activity_service.invalidate_activity_cache(updated.slug)
        return _to_developer_profile_response(updated)

    async def link_github_account(
        self,
        slug: str,
        username: str,
        adapter: GitHubProfileAdapterProtocol,
    ) -> DeveloperProfileResponse:
        """Link a public GitHub account to a Gitlee profile (non-OAuth username claim)."""
        profile = await self._repository.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")

        cleaned_username = username.strip()
        if (
            profile.github_profile is not None
            and profile.github_profile.username.lower() != cleaned_username.lower()
        ):
            raise ProviderOwnershipConflictError(
                f"Developer '{slug}' already has GitHub account "
                f"'{profile.github_profile.username}' linked"
            )
        sid = self._session_id()
        if sid is not None and profile.github_profile is None:
            links_count = await self._repository.count_provider_links_for_session()
            if links_count >= self._settings.gitlee_session_max_provider_links:
                raise SessionQuotaExceededError(
                    "Session provider link quota reached "
                    f"(max {self._settings.gitlee_session_max_provider_links})."
                )

        existing_provider = await self._repository.get_github_profile_by_username(cleaned_username)
        if (
            existing_provider is not None
            and existing_provider.developer_profile_id is not None
            and existing_provider.developer_profile_id != profile.id
        ):
            raise ProviderOwnershipConflictError(
                f"GitHub account '{cleaned_username}' is already linked to another developer"
            )

        if hasattr(adapter, "get_profile_details"):
            provider_data = await adapter.get_profile_details(cleaned_username)
        else:
            provider_data = await adapter.get_profile(cleaned_username)

        await self._repository.link_github_profile(profile.id, provider_data)
        refreshed = await self._repository.get_by_id(profile.id) or profile
        if self._activity_service is not None:
            await self._activity_service.rebuild_developer_activity(refreshed.slug)
        await self._invalidate_profile_caches(
            refreshed, extra_github_username=provider_data.username
        )
        return _to_developer_profile_response(refreshed)

    async def link_leetcode_account(
        self,
        slug: str,
        username: str,
        profile_adapter: LeetCodeProfileAdapterProtocol,
        statistics_adapter: LeetCodeStatisticsAdapterProtocol | None = None,
    ) -> DeveloperProfileResponse:
        """Link a public LeetCode account to a Gitlee profile (non-OAuth username claim)."""
        profile = await self._repository.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")

        cleaned_username = username.strip()
        if (
            profile.leetcode_profile is not None
            and profile.leetcode_profile.username.lower() != cleaned_username.lower()
        ):
            raise ProviderOwnershipConflictError(
                f"Developer '{slug}' already has LeetCode account "
                f"'{profile.leetcode_profile.username}' linked"
            )
        sid = self._session_id()
        if sid is not None and profile.leetcode_profile is None:
            links_count = await self._repository.count_provider_links_for_session()
            if links_count >= self._settings.gitlee_session_max_provider_links:
                raise SessionQuotaExceededError(
                    "Session provider link quota reached "
                    f"(max {self._settings.gitlee_session_max_provider_links})."
                )

        existing_provider = await self._repository.get_leetcode_profile_by_username(
            cleaned_username
        )
        if (
            existing_provider is not None
            and existing_provider.developer_profile_id is not None
            and existing_provider.developer_profile_id != profile.id
        ):
            raise ProviderOwnershipConflictError(
                f"LeetCode account '{cleaned_username}' is already linked to another developer"
            )

        if hasattr(profile_adapter, "get_profile_details"):
            provider_data = await profile_adapter.get_profile_details(cleaned_username)
        else:
            provider_data = await profile_adapter.get_profile(cleaned_username)

        stats: LeetCodeStatsRecord | None = None
        if statistics_adapter is not None:
            stats = await statistics_adapter.get_statistics(cleaned_username)

        await self._repository.link_leetcode_profile(profile.id, provider_data, stats=stats)
        refreshed = await self._repository.get_by_id(profile.id) or profile
        if self._activity_service is not None:
            await self._activity_service.rebuild_developer_activity(refreshed.slug)
        await self._invalidate_profile_caches(
            refreshed, extra_leetcode_username=provider_data.username
        )
        return _to_developer_profile_response(refreshed)

    async def unlink_github_account(self, slug: str) -> DeveloperProfileResponse:
        """Unlink GitHub from a Gitlee profile while preserving historical provider data."""
        profile = await self._repository.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")
        if profile.github_profile is None:
            raise ProfileNotFoundError(
                f"Developer profile '{slug}' has no linked GitHub account"
            )

        old_username = profile.github_profile.username
        await self._repository.unlink_github_profile(profile.id)
        refreshed = await self._repository.get_by_id(profile.id) or profile
        if self._activity_service is not None:
            await self._activity_service.rebuild_developer_activity(refreshed.slug)
        await self._invalidate_profile_caches(refreshed, extra_github_username=old_username)
        return _to_developer_profile_response(refreshed)

    async def unlink_leetcode_account(self, slug: str) -> DeveloperProfileResponse:
        """Unlink LeetCode from a Gitlee profile while preserving historical provider data."""
        profile = await self._repository.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")
        if profile.leetcode_profile is None:
            raise ProfileNotFoundError(
                f"Developer profile '{slug}' has no linked LeetCode account"
            )

        old_username = profile.leetcode_profile.username
        await self._repository.unlink_leetcode_profile(profile.id)
        refreshed = await self._repository.get_by_id(profile.id) or profile
        if self._activity_service is not None:
            await self._activity_service.rebuild_developer_activity(refreshed.slug)
        await self._invalidate_profile_caches(refreshed, extra_leetcode_username=old_username)
        return _to_developer_profile_response(refreshed)

    async def get_github_profile(self, username: str) -> GitHubProfileResponse | None:
        """Retrieve a linked GitHubProfile by GitHub username using Redis cache."""
        cache_key = CacheKeys.github_profile(username, session_id=self._session_id())
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return GitHubProfileResponse.model_validate(cached)

        gh = await self._repository.get_github_profile_by_username(username)
        if gh is None:
            return None
        response = _to_github_profile_response(gh)
        if self._cache is not None:
            await self._cache.set_json(
                cache_key,
                response.model_dump(mode="json"),
                ttl_seconds=self._ttl.profile_seconds,
            )
        return response

    async def get_leetcode_profile(self, username: str) -> LeetCodeProfileResponse | None:
        """Retrieve a linked LeetCodeProfile by username using Redis cache."""
        cache_key = CacheKeys.leetcode_profile(username, session_id=self._session_id())
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return LeetCodeProfileResponse.model_validate(cached)

        lc = await self._repository.get_leetcode_profile_by_username(username)
        if lc is None:
            return None
        response = _to_leetcode_profile_response(lc)
        if self._cache is not None:
            await self._cache.set_json(
                cache_key,
                response.model_dump(mode="json"),
                ttl_seconds=self._ttl.profile_seconds,
            )
        return response

    async def get_leetcode_statistics(self, username: str) -> LeetCodeStatisticsResponse | None:
        """Retrieve normalized LeetCode problem-solving statistics using Redis cache."""
        cache_key = CacheKeys.leetcode_statistics(username, session_id=self._session_id())
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return LeetCodeStatisticsResponse.model_validate(cached)

        lc = await self._repository.get_leetcode_profile_by_username(username)
        if lc is None:
            return None
        response = LeetCodeStatisticsResponse(
            username=lc.username,
            ranking=lc.ranking,
            total_solved=lc.total_solved,
            easy_solved=lc.easy_solved,
            medium_solved=lc.medium_solved,
            hard_solved=lc.hard_solved,
            accepted_submissions=lc.accepted_submissions,
            total_submissions=lc.total_submissions,
            acceptance_rate=lc.acceptance_rate,
            last_synced_at=lc.last_synced_at,
        )
        if self._cache is not None:
            await self._cache.set_json(
                cache_key,
                response.model_dump(mode="json"),
                ttl_seconds=self._ttl.statistics_seconds,
            )
        return response
