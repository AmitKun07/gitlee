from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.github import GitHubProfile
from app.models.leetcode import LeetCodeProfile
from app.models.profile import DeveloperProfile
from app.repositories.exceptions import DuplicateProfileError, ProviderOwnershipConflictError
from app.schemas.common import (
    GitHubProfileData,
    LeetCodeProfileData,
    LeetCodeStatsRecord,
    NormalizedDeveloperProfile,
)


class ProfileRepository:
    """SQLAlchemy async repository for developer and platform profiles scoped by session."""

    def __init__(self, session: AsyncSession, session_scope_id: UUID | None = None) -> None:
        self._session = session
        self.session_scope_id = session_scope_id

    def _apply_dev_scope(self, stmt: object) -> object:
        if self.session_scope_id is not None:
            return stmt.where(DeveloperProfile.anonymous_session_id == self.session_scope_id)  # type: ignore[attr-defined]
        return stmt

    def _apply_gh_scope(self, stmt: object) -> object:
        if self.session_scope_id is not None:
            return stmt.where(GitHubProfile.anonymous_session_id == self.session_scope_id)  # type: ignore[attr-defined]
        return stmt

    def _apply_lc_scope(self, stmt: object) -> object:
        if self.session_scope_id is not None:
            return stmt.where(LeetCodeProfile.anonymous_session_id == self.session_scope_id)  # type: ignore[attr-defined]
        return stmt

    async def list_for_session(self) -> list[DeveloperProfile]:
        """List all DeveloperProfiles owned by the active session."""
        if self.session_scope_id is None:
            return []
        stmt = (
            select(DeveloperProfile)
            .where(DeveloperProfile.anonymous_session_id == self.session_scope_id)
            .options(
                selectinload(DeveloperProfile.github_profile),
                selectinload(DeveloperProfile.leetcode_profile),
            )
            .order_by(DeveloperProfile.created_at.desc())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def count_for_session(self) -> int:
        """Count DeveloperProfiles belonging to the active session."""
        if self.session_scope_id is None:
            return 0
        stmt = select(func.count(DeveloperProfile.id)).where(
            DeveloperProfile.anonymous_session_id == self.session_scope_id
        )
        return int((await self._session.execute(stmt)).scalar_one() or 0)

    async def count_provider_links_for_session(self) -> int:
        """Count active linked GitHub + LeetCode profiles owned by the active session."""
        if self.session_scope_id is None:
            return 0
        gh_stmt = select(func.count(GitHubProfile.id)).where(
            GitHubProfile.anonymous_session_id == self.session_scope_id,
            GitHubProfile.developer_profile_id.is_not(None),
        )
        lc_stmt = select(func.count(LeetCodeProfile.id)).where(
            LeetCodeProfile.anonymous_session_id == self.session_scope_id,
            LeetCodeProfile.developer_profile_id.is_not(None),
        )
        gh_count = int((await self._session.execute(gh_stmt)).scalar_one() or 0)
        lc_count = int((await self._session.execute(lc_stmt)).scalar_one() or 0)
        return gh_count + lc_count

    async def get_by_slug(self, slug: str) -> DeveloperProfile | None:
        """Load a DeveloperProfile by slug (case-insensitive) within session scope."""
        stmt = (
            select(DeveloperProfile)
            .where(func.lower(DeveloperProfile.slug) == slug.lower())
            .options(
                selectinload(DeveloperProfile.github_profile),
                selectinload(DeveloperProfile.leetcode_profile),
            )
            .execution_options(populate_existing=True)
        )
        stmt = self._apply_dev_scope(stmt)  # type: ignore[assignment]
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_by_id(self, profile_id: UUID) -> DeveloperProfile | None:
        """Load a DeveloperProfile by UUID within session scope."""
        stmt = (
            select(DeveloperProfile)
            .where(DeveloperProfile.id == profile_id)
            .options(
                selectinload(DeveloperProfile.github_profile),
                selectinload(DeveloperProfile.leetcode_profile),
            )
            .execution_options(populate_existing=True)
        )
        stmt = self._apply_dev_scope(stmt)  # type: ignore[assignment]
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def create_profile(
        self,
        *,
        slug: str,
        display_name: str,
        timezone_name: str = "UTC",
        avatar_url: str | None = None,
        bio: str | None = None,
    ) -> DeveloperProfile:
        """Create a DeveloperProfile bound to session_scope_id when provided."""
        profile = DeveloperProfile(
            anonymous_session_id=self.session_scope_id,
            slug=slug.lower(),
            display_name=display_name,
            timezone=timezone_name,
            avatar_url=avatar_url,
            bio=bio,
        )
        self._session.add(profile)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise DuplicateProfileError(f"Developer profile slug '{slug}' already exists") from exc
        return await self.get_by_id(profile.id) or profile

    async def get_or_create(
        self, slug: str, display_name: str, timezone_name: str = "UTC"
    ) -> DeveloperProfile:
        """Fetch an existing DeveloperProfile by slug in session or create a new one."""
        existing = await self.get_by_slug(slug)
        if existing is not None:
            return existing
        return await self.create_profile(
            slug=slug,
            display_name=display_name,
            timezone_name=timezone_name,
        )

    async def update_profile(
        self,
        profile: DeveloperProfile,
        *,
        display_name: str | None = None,
        timezone_name: str | None = None,
        avatar_url: str | None = None,
        bio: str | None = None,
        fields_set: set[str] | None = None,
    ) -> DeveloperProfile:
        """Update mutable DeveloperProfile metadata fields."""
        active_fields = fields_set or set()
        if "display_name" in active_fields and display_name is not None:
            profile.display_name = display_name
        if "timezone" in active_fields and timezone_name is not None:
            profile.timezone = timezone_name
        if "avatar_url" in active_fields:
            profile.avatar_url = avatar_url
        if "bio" in active_fields:
            profile.bio = bio

        await self._session.flush()
        await self._session.refresh(profile)
        return await self.get_by_id(profile.id) or profile

    @staticmethod
    def _apply_github_fields(
        target: GitHubProfile,
        profile: GitHubProfileData | NormalizedDeveloperProfile,
        now: datetime,
    ) -> None:
        is_full = isinstance(profile, GitHubProfileData)
        target.username = profile.username
        target.display_name = profile.display_name
        target.avatar_url = profile.avatar_url
        target.profile_url = profile.profile_url
        target.last_synced_at = now
        if is_full:
            target.provider_user_id = profile.provider_user_id
            target.bio = profile.bio
            target.public_repos = profile.public_repos
            target.followers = profile.followers
            target.following = profile.following

    @staticmethod
    def _apply_leetcode_fields(
        target: LeetCodeProfile,
        profile: LeetCodeProfileData | NormalizedDeveloperProfile | None,
        stats: LeetCodeStatsRecord | None,
        resolved_username: str,
        now: datetime,
    ) -> None:
        is_full = isinstance(profile, LeetCodeProfileData)
        target.username = resolved_username
        target.last_synced_at = now
        if profile is not None:
            target.display_name = profile.display_name
            target.avatar_url = profile.avatar_url
            target.profile_url = profile.profile_url
            if is_full:
                target.bio = profile.bio
                target.country = profile.country
                target.github_url = profile.github_url
                target.ranking = profile.ranking

        if stats is not None:
            if stats.ranking is not None:
                target.ranking = stats.ranking
            target.total_solved = stats.total_solved
            target.easy_solved = stats.easy_solved
            target.medium_solved = stats.medium_solved
            target.hard_solved = stats.hard_solved
            target.accepted_submissions = stats.accepted_submissions
            target.total_submissions = stats.total_submissions
            target.acceptance_rate = stats.acceptance_rate

    async def _resolve_profile_session_id(self, developer_profile_id: UUID) -> UUID | None:
        if self.session_scope_id is not None:
            return self.session_scope_id
        stmt = select(DeveloperProfile.anonymous_session_id).where(
            DeveloperProfile.id == developer_profile_id
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def upsert_github_profile(
        self,
        developer_profile_id: UUID,
        profile: GitHubProfileData | NormalizedDeveloperProfile,
    ) -> GitHubProfile:
        """Insert or update a GitHubProfile linked to a DeveloperProfile."""
        return await self.link_github_profile(developer_profile_id, profile)

    async def link_github_profile(
        self,
        developer_profile_id: UUID,
        profile: GitHubProfileData | NormalizedDeveloperProfile,
    ) -> GitHubProfile:
        """Atomically link or refresh a GitHubProfile scoped to the developer's session."""
        now = datetime.now(UTC)
        dev_owned = await self.get_github_profile_by_developer_id(developer_profile_id)
        if dev_owned is not None and dev_owned.username.lower() != profile.username.lower():
            raise ProviderOwnershipConflictError(
                f"Developer profile already linked to GitHub account '{dev_owned.username}'"
            )

        by_username = await self.get_github_profile_by_username(profile.username)
        if (
            by_username is not None
            and by_username.developer_profile_id is not None
            and by_username.developer_profile_id != developer_profile_id
        ):
            raise ProviderOwnershipConflictError(
                f"GitHub account '{profile.username}' is already linked to another developer"
            )

        target = dev_owned or by_username
        if target is None:
            owner_sess_id = await self._resolve_profile_session_id(developer_profile_id)
            target = GitHubProfile(
                anonymous_session_id=owner_sess_id,
                developer_profile_id=developer_profile_id,
                username=profile.username,
                profile_url=profile.profile_url,
            )
            self._apply_github_fields(target, profile, now)
            self._session.add(target)
        else:
            target.developer_profile_id = developer_profile_id
            self._apply_github_fields(target, profile, now)

        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ProviderOwnershipConflictError(
                f"Concurrent linking conflict for GitHub account '{profile.username}'"
            ) from exc
        return target

    async def upsert_leetcode_profile(
        self,
        developer_profile_id: UUID,
        profile: LeetCodeProfileData | NormalizedDeveloperProfile | None,
        stats: LeetCodeStatsRecord | None = None,
        username_hint: str | None = None,
    ) -> LeetCodeProfile:
        """Insert or update a LeetCodeProfile scoped to the developer's session."""
        now = datetime.now(UTC)
        resolved_username = (
            profile.username
            if profile is not None
            else (stats.username if stats is not None else username_hint)
        )
        if not resolved_username:
            raise ValueError("Cannot upsert LeetCodeProfile without a username")

        dev_owned = await self.get_leetcode_profile_by_developer_id(developer_profile_id)
        if dev_owned is not None and dev_owned.username.lower() != resolved_username.lower():
            raise ProviderOwnershipConflictError(
                f"Developer profile already linked to LeetCode account '{dev_owned.username}'"
            )

        by_username = await self.get_leetcode_profile_by_username(resolved_username)
        if (
            by_username is not None
            and by_username.developer_profile_id is not None
            and by_username.developer_profile_id != developer_profile_id
        ):
            raise ProviderOwnershipConflictError(
                f"LeetCode account '{resolved_username}' is already linked to another developer"
            )

        target = dev_owned or by_username
        if target is None:
            owner_sess_id = await self._resolve_profile_session_id(developer_profile_id)
            target = LeetCodeProfile(
                anonymous_session_id=owner_sess_id,
                developer_profile_id=developer_profile_id,
                username=resolved_username,
                profile_url=(
                    profile.profile_url
                    if profile is not None
                    else f"https://leetcode.com/u/{resolved_username}/"
                ),
            )
            self._apply_leetcode_fields(target, profile, stats, resolved_username, now)
            self._session.add(target)
        else:
            target.developer_profile_id = developer_profile_id
            self._apply_leetcode_fields(target, profile, stats, resolved_username, now)

        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ProviderOwnershipConflictError(
                f"Concurrent linking conflict for LeetCode account '{resolved_username}'"
            ) from exc
        return target

    async def link_leetcode_profile(
        self,
        developer_profile_id: UUID,
        profile: LeetCodeProfileData | NormalizedDeveloperProfile,
        stats: LeetCodeStatsRecord | None = None,
    ) -> LeetCodeProfile:
        """Atomically link or refresh a LeetCodeProfile for a DeveloperProfile."""
        return await self.upsert_leetcode_profile(
            developer_profile_id=developer_profile_id,
            profile=profile,
            stats=stats,
        )

    async def unlink_github_profile(self, developer_profile_id: UUID) -> bool:
        """Unlink a GitHubProfile without deleting historical profile or activity rows."""
        gh = await self.get_github_profile_by_developer_id(developer_profile_id)
        if gh is None:
            return False
        gh.developer_profile_id = None
        await self._session.flush()
        return True

    async def unlink_leetcode_profile(self, developer_profile_id: UUID) -> bool:
        """Unlink a LeetCodeProfile without deleting historical profile or submission rows."""
        lc = await self.get_leetcode_profile_by_developer_id(developer_profile_id)
        if lc is None:
            return False
        lc.developer_profile_id = None
        await self._session.flush()
        return True

    async def get_github_profile_by_username(self, username: str) -> GitHubProfile | None:
        """Return a persisted GitHubProfile by username within session scope."""
        stmt = select(GitHubProfile).where(
            func.lower(GitHubProfile.username) == username.lower()
        )
        stmt = self._apply_gh_scope(stmt)  # type: ignore[assignment]
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_leetcode_profile_by_username(self, username: str) -> LeetCodeProfile | None:
        """Return a persisted LeetCodeProfile by username within session scope."""
        stmt = select(LeetCodeProfile).where(
            func.lower(LeetCodeProfile.username) == username.lower()
        )
        stmt = self._apply_lc_scope(stmt)  # type: ignore[assignment]
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_github_profile_by_developer_id(
        self, developer_profile_id: UUID
    ) -> GitHubProfile | None:
        """Return the GitHubProfile currently linked to a DeveloperProfile."""
        stmt = select(GitHubProfile).where(
            GitHubProfile.developer_profile_id == developer_profile_id
        )
        stmt = self._apply_gh_scope(stmt)  # type: ignore[assignment]
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_leetcode_profile_by_developer_id(
        self, developer_profile_id: UUID
    ) -> LeetCodeProfile | None:
        """Return the LeetCodeProfile currently linked to a DeveloperProfile."""
        stmt = select(LeetCodeProfile).where(
            LeetCodeProfile.developer_profile_id == developer_profile_id
        )
        stmt = self._apply_lc_scope(stmt)  # type: ignore[assignment]
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_developer_by_github_username(self, username: str) -> DeveloperProfile | None:
        """Resolve a GitHub username to its linked DeveloperProfile within session scope."""
        stmt = (
            select(DeveloperProfile)
            .join(GitHubProfile, GitHubProfile.developer_profile_id == DeveloperProfile.id)
            .where(func.lower(GitHubProfile.username) == username.lower())
            .options(
                selectinload(DeveloperProfile.github_profile),
                selectinload(DeveloperProfile.leetcode_profile),
            )
            .execution_options(populate_existing=True)
        )
        stmt = self._apply_dev_scope(stmt)  # type: ignore[assignment]
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_developer_by_leetcode_username(self, username: str) -> DeveloperProfile | None:
        """Resolve a LeetCode username to its linked DeveloperProfile within session scope."""
        stmt = (
            select(DeveloperProfile)
            .join(LeetCodeProfile, LeetCodeProfile.developer_profile_id == DeveloperProfile.id)
            .where(func.lower(LeetCodeProfile.username) == username.lower())
            .options(
                selectinload(DeveloperProfile.github_profile),
                selectinload(DeveloperProfile.leetcode_profile),
            )
            .execution_options(populate_existing=True)
        )
        stmt = self._apply_dev_scope(stmt)  # type: ignore[assignment]
        return (await self._session.execute(stmt)).scalar_one_or_none()
