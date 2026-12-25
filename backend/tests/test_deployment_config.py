from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Response
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request

from app.core.config import Settings, normalize_asyncpg_database_url
from app.core.session_security import clear_session_cookie, set_session_cookie, validate_csrf_origin
from app.db.session import get_db_session
from app.main import app


def test_neon_database_url_normalization_and_pooler_detection() -> None:
    pooled = (
        "postgres://neondb_owner:secret@ep-cool-123-pooler.ap-south-1.aws.neon.tech/"
        "gitlee?sslmode=require&channel_binding=require"
    )
    normalized, args = normalize_asyncpg_database_url(pooled)
    assert normalized.startswith("postgresql+asyncpg://neondb_owner:secret@")
    assert "sslmode=" not in normalized
    assert "channel_binding=" not in normalized
    assert args["ssl"] == "require"
    assert args["statement_cache_size"] == 0

    settings = Settings(
        _env_file=None,
        database_url=pooled,
        direct_database_url=(
            "postgresql://neondb_owner:secret@ep-cool-123.ap-south-1.aws.neon.tech/"
            "gitlee?sslmode=require"
        ),
        db_pool_size=3,
        db_max_overflow=2,
    )
    assert settings.async_database_connect_args["statement_cache_size"] == 0
    assert settings.async_database_connect_args["ssl"] == "require"
    assert "-pooler." not in settings.alembic_database_url
    assert settings.alembic_database_url.startswith("postgresql+asyncpg://")
    assert "statement_cache_size" not in settings.alembic_database_connect_args


def test_upstash_redis_uses_single_db_zero_and_celery_tls() -> None:
    settings = Settings(
        _env_file=None,
        redis_url="rediss://default:tok123@fun-crab-12345.upstash.io:6379/0",
    )
    assert settings.is_single_db_redis is True
    assert settings.resolved_celery_broker_url.endswith(":6379/0")
    assert settings.resolved_celery_result_backend.endswith(":6379/0")


def test_session_cookie_domain_and_trusted_proxy_csrf_origin() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url=(
            "postgresql://user:pass@ep-cool-123-pooler.ap-south-1.aws.neon.tech/"
            "gitlee?sslmode=require"
        ),
        redis_url="rediss://default:tok123@fun-crab-12345.upstash.io:6379/0",
        cors_origins=["https://app.example.com"],
        gitlee_session_cookie_domain=".example.com",
        gitlee_trusted_proxy_headers=True,
    )
    res = Response()
    set_session_cookie(res, raw_token="tok_abc", settings=settings, max_age_seconds=3600)
    header = res.headers.get("set-cookie", "")
    assert "Domain=.example.com" in header
    assert "HttpOnly" in header
    assert "Secure" in header
    assert "SameSite=lax" in header
    assert "samesite=lax" in header.lower()

    clear_res = Response()
    clear_session_cookie(clear_res, settings)
    assert "Domain=.example.com" in clear_res.headers.get("set-cookie", "")

    req = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/profiles",
            "scheme": "http",
            "headers": [
                (b"host", b"api.example.com"),
                (b"origin", b"https://app.example.com"),
                (b"x-forwarded-proto", b"https"),
                (b"sec-fetch-site", b"same-site"),
                (b"cookie", b"gitlee_session=tok_abc"),
            ],
        }
    )
    validate_csrf_origin(req, settings)


@pytest.mark.asyncio
async def test_internal_maintenance_endpoints_require_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api.v1.endpoints import maintenance as maint_ep

    fake_session = AsyncMock()
    app.dependency_overrides[get_db_session] = lambda: fake_session

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            # Disabled cleanly (503) when GITLEE_MAINTENANCE_TOKEN is unset
            no_secret = Settings(_env_file=None, gitlee_maintenance_token=None)
            app.dependency_overrides[maint_ep.get_settings] = lambda: no_secret
            r_disabled = await client.post("/api/v1/internal/maintenance/cleanup-sessions")
            assert r_disabled.status_code == 503

            # Rejects missing/invalid token with 403 when configured
            with_secret = Settings(
                _env_file=None,
                gitlee_maintenance_token="super-secret-maint-token",
                gitlee_api_rate_limit_enabled=False,
            )
            app.dependency_overrides[maint_ep.get_settings] = lambda: with_secret
            r_wrong = await client.post(
                "/api/v1/internal/maintenance/cleanup-sessions",
                headers={"X-Gitlee-Maintenance-Token": "wrong"},
            )
            assert r_wrong.status_code == 403

            monkeypatch.setattr(
                maint_ep,
                "run_cleanup_expired_sessions",
                AsyncMock(return_value={"status": "ok", "purged_sessions": 4}),
            )
            r_ok = await client.post(
                "/api/v1/internal/maintenance/cleanup-sessions",
                headers={"X-Gitlee-Maintenance-Token": "super-secret-maint-token"},
            )
            assert r_ok.status_code == 200
            assert r_ok.json() == {"status": "ok", "purged_sessions": 4}
    finally:
        app.dependency_overrides.clear()


def test_celery_app_respects_disabled_beat_and_concurrency() -> None:
    from app.tasks import celery_app as celery_mod

    celery_mod.celery_app.loader.import_default_modules()
    assert "gitlee.tasks.sync_github_user" in celery_mod.celery_app.tasks
    assert "gitlee.tasks.sync_leetcode_user" in celery_mod.celery_app.tasks
    assert "gitlee.tasks.cleanup_expired_sessions" in celery_mod.celery_app.tasks
    assert isinstance(celery_mod.celery_app.conf.worker_prefetch_multiplier, int)
    assert celery_mod.celery_app.conf.worker_prefetch_multiplier == 1
    assert celery_mod.build_beat_schedule(False) == {}
    assert "gitlee-cleanup-expired-sessions" in celery_mod.build_beat_schedule(True)
    _ = MagicMock(return_value=datetime.now(UTC))


def test_api_bind_settings_and_trusted_cloudflare_ip_hash() -> None:
    from pydantic import ValidationError

    from app.core.rate_limit import get_client_ip_hash

    default_cfg = Settings(_env_file=None)
    assert default_cfg.api_host == "127.0.0.1"
    assert default_cfg.api_port == 8000

    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_port=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_port=70000)

    trusted_cfg = Settings(_env_file=None, gitlee_trusted_proxy_headers=True)
    req_cf = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/health",
            "headers": [
                (b"cf-connecting-ip", b"203.0.113.55"),
                (b"x-forwarded-for", b"198.51.100.2, 10.0.1.86"),
            ],
            "client": ("127.0.0.1", 54321),
        }
    )
    req_direct_match = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/health",
            "headers": [(b"cf-connecting-ip", b"203.0.113.55")],
            "client": ("127.0.0.1", 11111),
        }
    )
    assert get_client_ip_hash(req_cf, trusted_cfg) == get_client_ip_hash(
        req_direct_match, trusted_cfg
    )


def test_example_env_templates_contain_no_secrets_or_tunnel_urls() -> None:
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[2]
    templates = [
        repo_root / ".env.example",
        repo_root / ".env.production.example",
        repo_root / ".env.test.example",
        repo_root / "frontend" / ".env.example",
    ]
    forbidden_markers = ("trycloudflare.com", "npg_", "ghp_", "github_pat_", "ep-dawn-cell")
    for template_path in templates:
        text = template_path.read_text(encoding="utf-8")
        for marker in forbidden_markers:
            assert marker not in text, f"Unexpected marker '{marker}' found in {template_path}"
