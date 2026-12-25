from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.api.dependencies import get_session_service
from app.api.v1.endpoints.profiles import get_profile_service
from app.core.config import Settings, get_settings, parse_cors_origins
from app.db.session import get_db_session
from app.main import create_app
from app.schemas.profile import DeveloperProfileResponse
from app.services.session import SessionService


class _FakeSessionRepo:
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

    async def get_active_by_token_hash(self, token_hash: str, *, now_utc=None):
        now = now_utc or datetime.now(UTC)
        row = self.rows.get(token_hash)
        if row is None or row.revoked_at is not None or row.expires_at <= now:
            return None
        return row

    async def touch_last_seen(self, session_id, *, seen_at=None):
        return None


def test_cors_origin_parsing_strips_trailing_slash_whitespace_and_supports_csv() -> None:
    assert parse_cors_origins('["https://gitlee-esfm.vercel.app/", "http://localhost:3000/"]') == [
        "https://gitlee-esfm.vercel.app",
        "http://localhost:3000",
    ]
    assert parse_cors_origins(
        " https://Gitlee-Esfm.Vercel.App/ , http://localhost:3000/ , "
        "https://gitlee-esfm.vercel.app "
    ) == [
        "https://gitlee-esfm.vercel.app",
        "http://localhost:3000",
    ]
    with pytest.raises(ValidationError, match="Wildcard CORS origins"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql://u:p@ep-1.aws.neon.tech/db?sslmode=require",
            redis_url="rediss://default:tok@demo.upstash.io:6379/0",
            cors_origins=["*"],
        )


@pytest.mark.asyncio
async def test_cors_preflight_and_session_creation_with_vercel_and_localhost_origins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env.production"
    env_file.write_text(
        "\n".join(
            [
                "ENVIRONMENT=production",
                "DATABASE_URL=postgresql://u:p@ep-demo-pooler.aws.neon.tech/gitlee?sslmode=require",
                "REDIS_URL=rediss://default:tok@demo.upstash.io:6379/0",
                'CORS_ORIGINS=["https://gitlee-esfm.vercel.app/", "http://localhost:3000/"]',
                "GITLEE_API_RATE_LIMIT_ENABLED=false",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("GITLEE_ENV", "production")
    monkeypatch.setenv("GITLEE_ENV_FILE", str(env_file))
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    get_settings.cache_clear()

    try:
        settings = get_settings()
        assert settings.cors_origins == [
            "https://gitlee-esfm.vercel.app",
            "http://localhost:3000",
        ]

        test_app = create_app()
        repo = _FakeSessionRepo()
        cache = AsyncMock()
        cache.acquire_lock.return_value = True
        svc = SessionService(repository=repo, cache=cache, settings=settings)

        async def fake_db():
            yield AsyncMock()

        test_app.dependency_overrides[get_db_session] = fake_db
        test_app.dependency_overrides[get_session_service] = lambda: svc

        vercel_origin = "https://gitlee-esfm.vercel.app"
        localhost_origin = "http://localhost:3000"
        evil_origin = "https://evil.example.net"

        async with AsyncClient(
            transport=ASGITransport(app=test_app), base_url="http://localhost:8000"
        ) as client:
            # 1. Approved Vercel origin receives 200 OK preflight with credentials & custom headers
            preflight_ok = await client.options(
                "/api/v1/session",
                headers={
                    "Origin": vercel_origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": (
                        "content-type, x-gitlee-session, x-request-id, x-correlation-id"
                    ),
                },
            )
            assert preflight_ok.status_code == 200
            assert preflight_ok.headers.get("access-control-allow-origin") == vercel_origin
            assert preflight_ok.headers.get("access-control-allow-credentials") == "true"
            allowed_headers = preflight_ok.headers.get("access-control-allow-headers", "").lower()
            for hdr in ("content-type", "x-gitlee-session", "x-request-id", "x-correlation-id"):
                assert hdr in allowed_headers

            # 2. Localhost origin remains supported when configured
            preflight_local = await client.options(
                "/api/v1/session",
                headers={
                    "Origin": localhost_origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            assert preflight_local.status_code == 200
            assert preflight_local.headers.get("access-control-allow-origin") == localhost_origin

            # 3. Unapproved origin is rejected cleanly on preflight
            preflight_bad = await client.options(
                "/api/v1/session",
                headers={
                    "Origin": evil_origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            assert preflight_bad.status_code == 400
            assert "access-control-allow-origin" not in preflight_bad.headers

            # 4. POST /api/v1/session succeeds for approved Vercel origin and returns CORS headers
            post_session = await client.post(
                "/api/v1/session",
                headers={"Origin": vercel_origin},
            )
            assert post_session.status_code == 201
            assert post_session.headers.get("access-control-allow-origin") == vercel_origin
            assert post_session.headers.get("access-control-allow-credentials") == "true"
            assert post_session.json()["active"] is True
            assert "set-cookie" in post_session.headers

            # 5. Cross-site CSRF check stays enforced when cookie is sent on a state mutation
            client.cookies.set("gitlee_session", "tok_dummy")
            csrf_blocked = await client.post(
                "/api/v1/session/refresh",
                headers={
                    "Origin": evil_origin,
                    "Sec-Fetch-Site": "cross-site",
                },
            )
            assert csrf_blocked.status_code == 403
    finally:
        get_settings.cache_clear()
        _ = timedelta


@pytest.mark.asyncio
async def test_session_to_profile_flow_and_missing_or_invalid_cookie_returns_401(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify why dropped cross-site SameSite=Lax cookies trigger 401 and how valid cookies pass."""
    env_file = tmp_path / ".env.production"
    env_file.write_text(
        "\n".join(
            [
                "ENVIRONMENT=production",
                "DATABASE_URL=postgresql://u:p@ep-demo-pooler.aws.neon.tech/gitlee?sslmode=require",
                "REDIS_URL=rediss://default:tok@demo.upstash.io:6379/0",
                'CORS_ORIGINS=["https://gitlee-esfm.vercel.app"]',
                "GITLEE_API_RATE_LIMIT_ENABLED=false",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("GITLEE_ENV", "production")
    monkeypatch.setenv("GITLEE_ENV_FILE", str(env_file))
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    get_settings.cache_clear()

    try:
        settings = get_settings()
        test_app = create_app()
        repo = _FakeSessionRepo()
        cache = AsyncMock()
        cache.acquire_lock.return_value = True
        svc = SessionService(repository=repo, cache=cache, settings=settings)

        async def fake_db():
            yield AsyncMock()

        created_profiles: list[DeveloperProfileResponse] = []
        fake_profile_svc = AsyncMock()

        async def fake_create_profile(
            *, display_name: str, slug: str | None = None, timezone_name: str = "UTC", **_kw
        ):
            now = datetime.now(UTC)
            item = DeveloperProfileResponse(
                id=uuid4(),
                slug=(slug or display_name).lower(),
                display_name=display_name,
                timezone=timezone_name,
                github_connected=False,
                leetcode_connected=False,
                created_at=now,
                updated_at=now,
            )
            created_profiles.append(item)
            return item

        fake_profile_svc.create_developer_profile.side_effect = fake_create_profile
        fake_profile_svc.list_developer_profiles.side_effect = lambda: list(created_profiles)

        test_app.dependency_overrides[get_db_session] = fake_db
        test_app.dependency_overrides[get_session_service] = lambda: svc
        # Note: get_profile_service still runs get_current_session unless overridden,
        # so keep real FastAPI dependency resolution for get_current_session and override
        # ProfileRepository/session auth cleanly via a small dependency wrapper:
        from fastapi import Depends

        from app.api.dependencies import get_current_session

        def _scoped_profile_service(_sess=Depends(get_current_session)):
            return fake_profile_svc

        test_app.dependency_overrides[get_profile_service] = _scoped_profile_service

        origin = "https://gitlee-esfm.vercel.app"
        async with AsyncClient(
            transport=ASGITransport(app=test_app), base_url="https://gitlee-esfm.vercel.app"
        ) as client:
            # 1. Missing session cookie on POST /api/v1/profiles returns exact 401
            # (simulates cross-site browser dropping SameSite=Lax cookie)
            missing_cookie = await client.post(
                "/api/v1/profiles",
                headers={"Origin": origin},
                json={"display_name": "Amit", "slug": "amit", "timezone": "Asia/Kolkata"},
            )
            assert missing_cookie.status_code == 401
            assert "Anonymous browser session cookie is missing" in missing_cookie.json()["detail"]

            # 2. Invalid and expired session cookies both return 401
            client.cookies.set("gitlee_session", "invalid_or_expired_token")
            invalid_cookie = await client.post(
                "/api/v1/profiles",
                headers={"Origin": origin, "Sec-Fetch-Site": "same-origin"},
                json={"display_name": "Amit", "slug": "amit", "timezone": "Asia/Kolkata"},
            )
            assert invalid_cookie.status_code == 401
            assert "invalid, expired, or revoked" in invalid_cookie.json()["detail"]

            from app.core.session_security import hash_session_token

            expired_raw = "expired_session_tok_xyz"
            await repo.create_session(
                token_hash=hash_session_token(expired_raw),
                masked_id="sess_...xyz",
                expires_at=datetime.now(UTC) - timedelta(minutes=5),
            )
            client.cookies.set("gitlee_session", expired_raw)
            expired_cookie = await client.post(
                "/api/v1/profiles",
                headers={"Origin": origin, "Sec-Fetch-Site": "same-origin"},
                json={"display_name": "Amit", "slug": "amit", "timezone": "Asia/Kolkata"},
            )
            assert expired_cookie.status_code == 401
            assert "invalid, expired, or revoked" in expired_cookie.json()["detail"]
            client.cookies.clear()

            # 3. Valid POST /api/v1/session -> Set-Cookie attributes -> POST & GET /api/v1/profiles
            init_resp = await client.post("/api/v1/session", headers={"Origin": origin})
            assert init_resp.status_code == 201
            set_cookie_header = init_resp.headers.get("set-cookie", "")
            assert "gitlee_session=" in set_cookie_header
            assert "HttpOnly" in set_cookie_header
            assert "SameSite=lax" in set_cookie_header
            assert "Secure" in set_cookie_header
            assert "Path=/" in set_cookie_header
            assert "Max-Age=" in set_cookie_header
            raw_cookie = client.cookies.get("gitlee_session")
            assert raw_cookie

            # Cross-site Sec-Fetch-Site with valid cookie is rejected (403 CSRF protection intact)
            cross_site_csrf = await client.post(
                "/api/v1/profiles",
                headers={"Origin": origin, "Sec-Fetch-Site": "cross-site"},
                json={"display_name": "Amit", "slug": "amit", "timezone": "Asia/Kolkata"},
            )
            assert cross_site_csrf.status_code == 403

            # Same-origin (or same-site) request with valid cookie succeeds -> 201 Created
            create_resp = await client.post(
                "/api/v1/profiles",
                headers={"Origin": origin, "Sec-Fetch-Site": "same-origin"},
                json={"display_name": "Amit", "slug": "amit", "timezone": "Asia/Kolkata"},
            )
            assert create_resp.status_code == 201
            assert create_resp.json()["slug"] == "amit"

            list_resp = await client.get(
                "/api/v1/profiles",
                headers={"Origin": origin, "Sec-Fetch-Site": "same-origin"},
            )
            assert list_resp.status_code == 200
            assert len(list_resp.json()) == 1
            assert list_resp.json()[0]["slug"] == "amit"
    finally:
        get_settings.cache_clear()
