from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.ai.context.builder import GroundedContextBuilder
from app.ai.conversation import AIConversationService, ConversationRepository
from app.ai.providers.mock import MockAIProvider
from app.api.dependencies import get_session_service
from app.api.v1.endpoints.ai import get_ai_conversation_service
from app.cache.redis import RedisManager
from app.core.config import Settings
from app.core.rate_limit import RateLimitResult
from app.core.url_safety import SSRFProtectionError, validate_avatar_url, validate_safe_external_url
from app.db.session import check_database_health, get_db_session
from app.integrations.base import BaseHTTPClient
from app.intelligence import IntelligenceService
from app.main import create_app
from app.schemas.profile import CreateDeveloperProfileRequest
from app.services.analytics import AnalyticsService
from app.services.session import SessionService


class _MemorySessionRepo:
    def __init__(self) -> None:
        self.rows: dict[str, SimpleNamespace] = {}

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
        return None

    async def update_expiry(self, session_id, *, expires_at, seen_at=None):
        return None

    async def update_metadata(self, session_id, *, metadata_json):
        return None

    async def revoke_session(self, session_id, *, revoked_at=None):
        for row in self.rows.values():
            if row.id == session_id:
                row.revoked_at = revoked_at or datetime.now(UTC)


def test_ssrf_and_url_validation_blocks_metadata_private_and_unsafe_schemes() -> None:
    assert (
        validate_safe_external_url(
            "https://api.github.com",
            allow_private_hosts=False,
            resolve_dns=False,
        )
        == "https://api.github.com"
    )
    assert (
        validate_safe_external_url(
            "http://localhost:11434",
            allow_private_hosts=True,
            resolve_dns=False,
        )
        == "http://localhost:11434"
    )

    for bad_url in (
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1:8000",
        "http://10.0.0.5/internal",
        "https://user:secret@api.github.com",
        "javascript:alert(1)",
        "file:///etc/passwd",
    ):
        with pytest.raises(SSRFProtectionError):
            validate_safe_external_url(bad_url, allow_private_hosts=False, resolve_dns=False)

    # Even when allow_private_hosts=True (Ollama local mode), cloud metadata stays blocked
    with pytest.raises(SSRFProtectionError):
        validate_safe_external_url(
            "http://169.254.169.254/latest/meta-data/",
            allow_private_hosts=True,
            resolve_dns=False,
        )

    assert validate_avatar_url("https://avatars.githubusercontent.com/u/1?v=4") is not None
    with pytest.raises(SSRFProtectionError):
        validate_avatar_url("javascript:alert(1)")

    with pytest.raises(ValidationError):
        CreateDeveloperProfileRequest(display_name="Test", avatar_url="http://127.0.0.1/img.png")

    with pytest.raises(ValidationError):
        CreateDeveloperProfileRequest(display_name="Test", bio="x" * 2001)


def test_production_settings_reject_insecure_cors_or_cookie_configs() -> None:
    prod_urls = {
        "database_url": "postgresql://u:p@ep-test-123.us-east-1.aws.neon.tech/gitlee?sslmode=require",
        "redis_url": "rediss://default:tok@test-123.upstash.io:6379/0",
    }
    with pytest.raises(ValidationError):
        Settings(environment="production", cors_origins=["*"], **prod_urls)

    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            gitlee_session_cookie_samesite="none",
            gitlee_session_cookie_secure=False,
            **prod_urls,
        )

    with pytest.raises(ValidationError):
        Settings(gitlee_session_ttl_hours=500, gitlee_session_max_lifetime_days=7)


def test_base_http_client_disables_redirects_by_default() -> None:
    client = BaseHTTPClient(
        base_url="https://api.github.com",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True})),
    )
    async_client = client._get_client()
    assert async_client.follow_redirects is False


@pytest.mark.asyncio
async def test_health_probes_sanitize_exception_strings() -> None:
    class _BrokenConnCtx:
        async def __aenter__(self):
            raise RuntimeError("postgresql+asyncpg://gitlee:supersecret@db:5432/gitlee failed")

        async def __aexit__(self, exc_type, exc, tb):
            return False

    fake_engine = SimpleNamespace(connect=lambda: _BrokenConnCtx())
    with patch("app.db.session.engine", fake_engine):
        ok, detail = await check_database_health()
    assert ok is False
    assert detail == "Database unavailable (RuntimeError)"
    assert "supersecret" not in detail

    fake_redis = AsyncMock()
    fake_redis.ping.side_effect = ConnectionError("redis://:redissecret@redis:6379/0 refused")
    mgr = RedisManager()
    mgr._client = fake_redis
    r_ok, r_detail = await mgr.ping()
    assert r_ok is False
    assert r_detail == "Redis unavailable (ConnectionError)"
    assert "redissecret" not in r_detail


@pytest.mark.asyncio
async def test_security_headers_csrf_sec_fetch_site_and_rate_limit() -> None:
    test_app = create_app()
    repo = _MemorySessionRepo()
    svc = SessionService(repository=repo, cache=None)
    db = AsyncMock()

    async def fake_db():
        yield db

    test_app.dependency_overrides[get_db_session] = fake_db
    test_app.dependency_overrides[get_session_service] = lambda: svc

    try:
        async with AsyncClient(
            transport=ASGITransport(app=test_app), base_url="http://localhost:8000"
        ) as client:
            live = await client.get("/health/live")
            assert live.status_code == 200
            assert live.headers["x-content-type-options"] == "nosniff"
            assert live.headers["x-frame-options"] == "DENY"
            assert live.headers["referrer-policy"] == "strict-origin-when-cross-origin"

            await client.post("/api/v1/session")

            # Sec-Fetch-Site: cross-site rejected even without Origin header
            csrf_sec = await client.patch(
                "/api/v1/session/preferences",
                headers={"Sec-Fetch-Site": "cross-site"},
                json={"compact_tables": False},
            )
            assert csrf_sec.status_code == 403

            # Rate-limit enforcement returns 429 + Retry-After header
            with patch(
                "app.api.dependencies.check_rate_limit",
                AsyncMock(
                    return_value=RateLimitResult(
                        allowed=False, limit=120, remaining=0, retry_after_seconds=42
                    )
                ),
            ):
                limited = await client.get("/api/v1/profiles")
            assert limited.status_code == 429
            assert limited.headers["retry-after"] == "42"
    finally:
        test_app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_cross_session_analytics_comparison_and_ai_conversation_blocked() -> None:
    test_app = create_app()
    session_repo = _MemorySessionRepo()
    session_svc = SessionService(repository=session_repo, cache=None)
    db = AsyncMock()

    async def fake_db():
        yield db

    # Empty analytics repository for any session that doesn't own 'secret-dev'
    class _SessionAwareAnalyticsRepo:
        def __init__(self, *, session_scope_id):
            self.session_scope_id = session_scope_id

        async def get_developer_by_slug(self, slug: str):
            return None

    def _build_ai_service(current_session=None):
        settings = Settings(gitlee_ai_enabled=True, gitlee_ai_provider="mock")
        repo = _SessionAwareAnalyticsRepo(session_scope_id=getattr(current_session, "id", None))
        analytics_svc = AnalyticsService(repository=repo, cache=None)
        intel_svc = IntelligenceService(
            repository=repo, analytics_service=analytics_svc, cache=None
        )
        builder = GroundedContextBuilder(
            analytics_service=analytics_svc,
            intelligence_service=intel_svc,
            cache=None,
            session_scope_id=getattr(current_session, "id", None),
        )
        return AIConversationService(
            provider=MockAIProvider(enabled=True),
            context_builder=builder,
            conversation_repo=ConversationRepository(cache=None),
            analytics_service=analytics_svc,
            intelligence_service=intel_svc,
            cache=None,
            settings=settings,
        )

    test_app.dependency_overrides[get_db_session] = fake_db
    test_app.dependency_overrides[get_session_service] = lambda: session_svc
    test_app.dependency_overrides[get_ai_conversation_service] = lambda: _build_ai_service()

    try:
        async with (
            AsyncClient(
                transport=ASGITransport(app=test_app), base_url="http://localhost:8000"
            ) as client_b,
        ):
            await client_b.post("/api/v1/session")

            # Cross-session analytics, comparison, and AI conversation access all denied (404)
            with patch(
                "app.repositories.analytics.AnalyticsRepository.get_developer_by_slug",
                AsyncMock(return_value=None),
            ):
                ana = await client_b.get("/api/v1/analytics/other-session-dev/overview")
                assert ana.status_code == 404

            with patch(
                "app.repositories.comparison.ComparisonRepository.get_profiles_pair",
                AsyncMock(return_value=(None, None)),
            ):
                cmp = await client_b.post(
                    "/api/v1/compare",
                    json={
                        "developer_a": "other-session-dev",
                        "developer_b": "another-dev",
                        "mode": "full",
                    },
                )
                assert cmp.status_code == 404

            ai_conv = await client_b.get(
                f"/api/v1/ai/conversations/{uuid4()}?developer_slug=other-session-dev"
            )
            assert ai_conv.status_code == 404
    finally:
        test_app.dependency_overrides.clear()
