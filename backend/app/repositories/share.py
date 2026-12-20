from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.profile import DeveloperProfile
from app.models.share import PublicShare


class PublicShareRepository:
    """Async repository managing opt-in revocable PublicShare records."""

    def __init__(self, session: AsyncSession, session_scope_id: UUID | None = None) -> None:
        self._session = session
        self.session_scope_id = session_scope_id

    async def get_by_profile_id(self, profile_id: UUID) -> PublicShare | None:
        stmt = select(PublicShare).where(PublicShare.developer_profile_id == profile_id)
        if self.session_scope_id is not None:
            stmt = stmt.where(PublicShare.anonymous_session_id == self.session_scope_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_active_by_token(self, share_token: str) -> PublicShare | None:
        stmt = (
            select(PublicShare)
            .where(
                PublicShare.share_token == share_token,
                PublicShare.is_active.is_(True),
            )
            .options(
                selectinload(PublicShare.developer_profile).selectinload(
                    DeveloperProfile.github_profile
                ),
                selectinload(PublicShare.developer_profile).selectinload(
                    DeveloperProfile.leetcode_profile
                ),
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def upsert_share(
        self,
        *,
        developer_profile_id: UUID,
        anonymous_session_id: UUID,
        share_token: str,
        visible_sections: dict[str, bool],
    ) -> PublicShare:
        existing = await self.get_by_profile_id(developer_profile_id)
        now = datetime.now(UTC)
        if existing is None:
            row = PublicShare(
                developer_profile_id=developer_profile_id,
                anonymous_session_id=anonymous_session_id,
                share_token=share_token,
                is_active=True,
                visible_sections=dict(visible_sections),
                published_at=now,
                revoked_at=None,
            )
            self._session.add(row)
            await self._session.flush()
            return row

        existing.visible_sections = dict(visible_sections)
        existing.is_active = True
        existing.revoked_at = None
        if existing.published_at is None:
            existing.published_at = now
        await self._session.flush()
        return existing

    async def rotate_token(self, share: PublicShare, *, new_token: str) -> PublicShare:
        share.share_token = new_token
        share.is_active = True
        share.revoked_at = None
        share.published_at = datetime.now(UTC)
        await self._session.flush()
        return share

    async def revoke(self, share: PublicShare) -> PublicShare:
        share.is_active = False
        share.revoked_at = datetime.now(UTC)
        await self._session.flush()
        return share
