from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_session_service
from app.cache.keys import CacheKeys
from app.core.config import Settings
from app.core.session_security import hash_session_token
from app.db.session import get_db_session
from app.main import app
from app.repositories.exceptions import SessionQuotaExceededError
from app.services.profile import ProfileService
from app.services.session import SessionService


class _InMemorySessionRepo:
    def __init__(self) -> None:
        self.rows: dict[str, SimpleNamespace] = {}
        self.touch_calls = 0

    async def create_session(self, *, token_hash, masked_id, expires_at, metadata_json=None):
        now = datetime.now(UTC)
        row = SimpleNamespace(
            id=uuid4(),
            session_token_hash=token_hash,
            masked_id=masked_id,
            last_seen_at=now,
            expires_at=expires_at,
            revoked_at=None,
            metadata_json=metadata_json or {"default_range_preset": "90d", "compact_tables": True},
            created_at=now,
            updated_at=now,
        )
        self.rows[token_hash] = row
        return row

    async def get_by_token_hash(self, token_hash: str):
        return self.rows.get(token_hash)

    async def get_active_by_token_hash(self, token_hash: str, *, now_utc=None):
        now = now_utc or datetime.now(UTC)
        row = self.rows.get(token_hash)
        if row is None or row.revoked_at is not None or row.expires_at <= now:
            return None
        return row

    async def touch_last_seen(self, session_id, *, seen_at=None):
        self.touch_calls += 1

    async def update_expiry(self, session_id, *, expires_at, seen_at=None):
        for row in self.rows.values():
            if row.id == session_id:
                row.expires_at = expires_at
                row.last_seen_at = seen_at or datetime.now(UTC)
                return row
        return None

    async def update_metadata(self, session_id, *, metadata_json):
        for row in self.rows.values():
            if row.id == session_id:
                row.metadata_json = metadata_json
                return row
        return None

    async def revoke_session(self, session_id, *, revoked_at=None):
        for row in self.rows.values():
            if row.id == session_id:
                row.revoked_at = revoked_at or datetime.now(UTC)


@pytest.mark.asyncio
async def test_session_lifecycle_cookie_reuse_refresh_and_revoke() -> None:
    repo = _InMemorySessionRepo()
    cache = AsyncMock()
    cache.acquire_lock.return_value = True
    cache.delete_pattern.return_value = 3
    settings = Settings(gitlee_session_ttl_hours=24, gitlee_session_max_lifetime_days=7)
    svc = SessionService(repository=repo, cache=cache, settings=settings)

    db = AsyncMock()

    async def fake_db():
        yield db

    app.dependency_overrides[get_db_session] = fake_db
    app.dependency_overrides[get_session_service] = lambda: svc
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            # 1. GET without cookie -> active=False
            init_get = await client.get("/api/v1/session")
            assert init_get.status_code == 200
            assert init_get.json()["active"] is False

            # 2. POST creates session and sets HttpOnly SameSite=lax cookie
            create_res = await client.post("/api/v1/session")
            assert create_res.status_code == 201
            body = create_res.json()
            assert body["active"] is True
            assert body["masked_id"].startswith("sess_...")
            set_cookie = create_res.headers.get("set-cookie", "")
            assert "HttpOnly" in set_cookie
            assert "SameSite=lax" in set_cookie
            raw_cookie = client.cookies.get("gitlee_session")
            assert raw_cookie is not None
            assert raw_cookie not in create_res.text

            # 3. Second POST reuses existing session cleanly (HTTP 200, not 201)
            reuse_res = await client.post("/api/v1/session")
            assert reuse_res.status_code == 200
            assert reuse_res.json()["masked_id"] == body["masked_id"]

            # 4. Update preferences and verify
            pref_res = await client.patch(
                "/api/v1/session/preferences",
                json={"default_range_preset": "30d", "compact_tables": False},
            )
            assert pref_res.status_code == 200
            assert pref_res.json()["preferences"]["default_range_preset"] == "30d"

            # 5. Refresh expiry
            refresh_res = await client.post("/api/v1/session/refresh")
            assert refresh_res.status_code == 200

            # 6. Revoke deletes session cookie and invalidates session Redis pattern
            del_res = await client.delete("/api/v1/session")
            assert del_res.status_code == 200
            assert del_res.json()["revoked"] is True
            cache.delete_pattern.assert_awaited_once()

            # 7. Protected endpoint rejects revoked cookie with 401
            client.cookies.set("gitlee_session", raw_cookie)
            rejected = await client.get("/api/v1/profiles")
            assert rejected.status_code == 401
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_csrf_origin_rejection_and_missing_or_expired_session_401() -> None:
    repo = _InMemorySessionRepo()
    svc = SessionService(repository=repo, cache=None)
    db = AsyncMock()

    async def fake_db():
        yield db

    app.dependency_overrides[get_db_session] = fake_db
    app.dependency_overrides[get_session_service] = lambda: svc
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            # Missing cookie -> 401
            no_cookie = await client.get("/api/v1/profiles")
            assert no_cookie.status_code == 401

            # Create valid session
            await client.post("/api/v1/session")

            # Cross-origin unsafe POST with cookie -> 403 CSRF
            evil_post = await client.post(
                "/api/v1/profiles",
                headers={"Origin": "https://attacker.example"},
                json={"display_name": "Evil"},
            )
            assert evil_post.status_code == 403

            # Expired session in DB -> 401
            raw_cookie = client.cookies.get("gitlee_session")
            assert raw_cookie is not None
            row = repo.rows[hash_session_token(raw_cookie)]
            row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            expired = await client.get("/api/v1/profiles")
            assert expired.status_code == 401
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_last_seen_throttling_session_cache_keys_and_profile_quotas() -> None:
    repo = _InMemorySessionRepo()
    cache = AsyncMock()
    cache.acquire_lock.side_effect = [True, False]
    svc = SessionService(repository=repo, cache=cache)
    row, raw, created = await svc.ensure_or_create(None)
    assert created is True and raw is not None

    # First validation acquires lock and touches DB; second is throttled
    await svc.validate_token(raw)
    await svc.validate_token(raw)
    assert repo.touch_calls == 1

    # Session-scoped Redis keys do not collide across sessions
    sid_a = uuid4()
    sid_b = uuid4()
    assert CacheKeys.developer_profile("amit", session_id=sid_a) != CacheKeys.developer_profile(
        "amit", session_id=sid_b
    )

    # Profile quota enforcement
    profile_repo = AsyncMock()
    profile_repo.session_scope_id = sid_a
    profile_repo.count_for_session.return_value = 2
    profile_svc = ProfileService(
        repository=profile_repo,
        cache=None,
        settings=Settings(gitlee_session_max_profiles=2),
    )
    with pytest.raises(SessionQuotaExceededError):
        await profile_svc.create_developer_profile(display_name="Third User", slug="third-user")
