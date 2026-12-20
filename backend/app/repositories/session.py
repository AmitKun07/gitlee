from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.session import AnonymousSession


class AnonymousSessionRepository:
    """SQLAlchemy async repository for anonymous browser session lifecycle & cleanup."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_session(
        self,
        *,
        token_hash: str,
        masked_id: str,
        expires_at: datetime,
        metadata_json: dict[str, Any] | None = None,
    ) -> AnonymousSession:
        now = datetime.now(UTC)
        row = AnonymousSession(
            session_token_hash=token_hash,
            masked_id=masked_id,
            last_seen_at=now,
            expires_at=expires_at,
            metadata_json=metadata_json or {"default_range_preset": "90d", "compact_tables": True},
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_by_token_hash(self, token_hash: str) -> AnonymousSession | None:
        stmt = select(AnonymousSession).where(
            AnonymousSession.session_token_hash == token_hash
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_active_by_token_hash(
        self, token_hash: str, *, now_utc: datetime | None = None
    ) -> AnonymousSession | None:
        now = now_utc or datetime.now(UTC)
        stmt = select(AnonymousSession).where(
            AnonymousSession.session_token_hash == token_hash,
            AnonymousSession.revoked_at.is_(None),
            AnonymousSession.expires_at > now,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def touch_last_seen(
        self,
        session_id: UUID,
        *,
        seen_at: datetime | None = None,
    ) -> None:
        now = seen_at or datetime.now(UTC)
        stmt = (
            update(AnonymousSession)
            .where(AnonymousSession.id == session_id)
            .values(last_seen_at=now)
        )
        await self._session.execute(stmt)

    async def update_expiry(
        self,
        session_id: UUID,
        *,
        expires_at: datetime,
        seen_at: datetime | None = None,
    ) -> AnonymousSession | None:
        now = seen_at or datetime.now(UTC)
        stmt = (
            update(AnonymousSession)
            .where(
                AnonymousSession.id == session_id,
                AnonymousSession.revoked_at.is_(None),
            )
            .values(expires_at=expires_at, last_seen_at=now)
            .returning(AnonymousSession)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def update_metadata(
        self,
        session_id: UUID,
        *,
        metadata_json: dict[str, Any],
    ) -> AnonymousSession | None:
        stmt = (
            update(AnonymousSession)
            .where(
                AnonymousSession.id == session_id,
                AnonymousSession.revoked_at.is_(None),
            )
            .values(metadata_json=metadata_json)
            .returning(AnonymousSession)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def revoke_session(
        self,
        session_id: UUID,
        *,
        revoked_at: datetime | None = None,
    ) -> None:
        now = revoked_at or datetime.now(UTC)
        stmt = (
            update(AnonymousSession)
            .where(AnonymousSession.id == session_id)
            .values(revoked_at=now)
        )
        await self._session.execute(stmt)

    async def purge_expired_or_revoked(
        self,
        *,
        cutoff_utc: datetime | None = None,
        grace_hours: int = 24,
    ) -> int:
        """Delete sessions expired past grace period or revoked, cascading session data."""
        now = cutoff_utc or datetime.now(UTC)
        revoked_cutoff = now - timedelta(hours=grace_hours)
        stmt = delete(AnonymousSession).where(
            (AnonymousSession.expires_at < now)
            | (
                AnonymousSession.revoked_at.is_not(None)
                & (AnonymousSession.revoked_at < revoked_cutoff)
            )
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)
