from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.cache.keys import CacheKeys
from app.cache.store import CacheStore
from app.core.config import Settings, get_settings
from app.core.session_security import generate_session_token, hash_session_token
from app.models.session import AnonymousSession
from app.repositories.session import AnonymousSessionRepository
from app.schemas.session import (
    SessionPreferences,
    SessionPreferencesUpdateRequest,
    SessionQuotaLimits,
    SessionRevokeResponse,
    SessionStatusResponse,
)


class SessionService:
    """Service managing anonymous browser session creation, reuse, refresh, and revocation."""

    def __init__(
        self,
        repository: AnonymousSessionRepository,
        cache: CacheStore | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._repo = repository
        self._cache = cache
        self._settings = settings or get_settings()

    def build_limits(self) -> SessionQuotaLimits:
        """Expose configured limits directly from backend Settings without fabrication."""
        return SessionQuotaLimits(
            max_profiles=self._settings.gitlee_session_max_profiles,
            max_provider_links=self._settings.gitlee_session_max_provider_links,
            ai_enabled=self._settings.gitlee_ai_enabled,
            ai_requests_per_minute=self._settings.gitlee_ai_rate_limit_requests_per_minute,
            ai_max_input_chars=self._settings.gitlee_ai_max_input_chars,
            session_ttl_hours=self._settings.gitlee_session_ttl_hours,
            session_max_lifetime_days=self._settings.gitlee_session_max_lifetime_days,
        )

    def to_status_response(self, row: AnonymousSession | None) -> SessionStatusResponse:
        limits = self.build_limits()
        if row is None:
            return SessionStatusResponse(active=False, limits=limits)
        prefs_raw = row.metadata_json or {}
        prefs = SessionPreferences.model_validate(
            {
                "default_range_preset": prefs_raw.get("default_range_preset", "90d"),
                "compact_tables": prefs_raw.get("compact_tables", True),
            }
        )
        return SessionStatusResponse(
            active=True,
            masked_id=row.masked_id,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            expires_at=row.expires_at,
            preferences=prefs,
            limits=limits,
        )

    async def validate_token(self, raw_token: str | None) -> AnonymousSession | None:
        """Validate token against active non-expired, non-revoked session rows."""
        if not raw_token or not raw_token.strip():
            return None
        token_hash = hash_session_token(raw_token.strip())
        row = await self._repo.get_active_by_token_hash(token_hash)
        if row is None:
            return None

        # Throttled last_seen_at update to avoid DB writes on every request
        await self.touch_session_throttled(row)
        return row

    async def touch_session_throttled(self, row: AnonymousSession) -> None:
        """Update last_seen_at in PostgreSQL at most once per throttle window."""
        now = datetime.now(UTC)
        throttle = self._settings.gitlee_session_last_seen_throttle_seconds
        if self._cache is not None:
            touch_key = CacheKeys.session_touch(row.id)
            acquired = await self._cache.acquire_lock(touch_key, "1", throttle)
            if not acquired:
                return
        elif row.last_seen_at and (now - row.last_seen_at).total_seconds() < throttle:
            return

        await self._repo.touch_last_seen(row.id, seen_at=now)
        row.last_seen_at = now

    async def get_status(self, raw_token: str | None) -> SessionStatusResponse:
        row = await self.validate_token(raw_token)
        return self.to_status_response(row)

    async def ensure_or_create(
        self, raw_token: str | None
    ) -> tuple[AnonymousSession, str | None, bool]:
        """Reuse valid session or mint a new one. Returns (row, new_raw_token, created)."""
        existing = await self.validate_token(raw_token)
        if existing is not None:
            return existing, None, False

        raw, token_hash, masked = generate_session_token()
        now = datetime.now(UTC)
        expires = now + timedelta(hours=self._settings.gitlee_session_ttl_hours)
        row = await self._repo.create_session(
            token_hash=token_hash,
            masked_id=masked,
            expires_at=expires,
        )
        return row, raw, True

    async def refresh_session(self, raw_token: str | None) -> AnonymousSession | None:
        """Extend session expiration up to max_lifetime_days from session creation."""
        existing = await self.validate_token(raw_token)
        if existing is None:
            return None

        now = datetime.now(UTC)
        hard_cap = existing.created_at + timedelta(
            days=self._settings.gitlee_session_max_lifetime_days
        )
        desired = now + timedelta(hours=self._settings.gitlee_session_ttl_hours)
        next_expiry = min(desired, hard_cap)
        if next_expiry <= existing.expires_at:
            return existing

        updated = await self._repo.update_expiry(
            existing.id, expires_at=next_expiry, seen_at=now
        )
        return updated or existing

    async def invalidate_session_cache(self, session_id: UUID) -> None:
        if self._cache is None:
            return
        await self._cache.delete_pattern(CacheKeys.session_pattern(session_id))

    async def revoke_session(self, raw_token: str | None) -> SessionRevokeResponse:
        """Revoke active session immediately and wipe its Redis namespace."""
        if not raw_token or not raw_token.strip():
            return SessionRevokeResponse(revoked=False, detail="No active session cookie provided.")
        token_hash = hash_session_token(raw_token.strip())
        row = await self._repo.get_by_token_hash(token_hash)
        if row is None or row.revoked_at is not None:
            return SessionRevokeResponse(
                revoked=False, detail="Session not found or already revoked."
            )
        await self._repo.revoke_session(row.id)
        await self.invalidate_session_cache(row.id)
        return SessionRevokeResponse(
            revoked=True,
            masked_id=row.masked_id,
            detail="Anonymous browser session terminated and cached workspace state cleared.",
        )

    async def update_preferences(
        self, row: AnonymousSession, payload: SessionPreferencesUpdateRequest
    ) -> SessionStatusResponse:
        current = dict(row.metadata_json or {})
        if payload.default_range_preset is not None:
            current["default_range_preset"] = payload.default_range_preset
        if payload.compact_tables is not None:
            current["compact_tables"] = payload.compact_tables
        updated = await self._repo.update_metadata(row.id, metadata_json=current)
        if updated is not None:
            row.metadata_json = updated.metadata_json
        return self.to_status_response(row)
