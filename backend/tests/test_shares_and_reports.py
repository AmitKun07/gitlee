import json
from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_session_service
from app.api.v1.endpoints.shares import (
    get_public_share_service,
    get_report_service,
    get_share_service,
)
from app.core.session_security import hash_session_token
from app.db.session import get_db_session
from app.main import app
from app.schemas.share import (
    PublicAnalyticsSummary,
    PublicCalendarDay,
    PublicCalendarSummary,
    PublicCoverageNotice,
    PublicDeveloperProfileResponse,
    PublicGitHubSummary,
    PublicInsightItem,
    PublicLeetCodeSummary,
    ShareSettingsResponse,
    ShareVisibilityConfig,
)
from app.services.report import render_report_bytes
from app.services.session import SessionService


class _MemSessionRepo:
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


def test_report_rendering_json_csv_sanitization_and_pdf() -> None:
    sample = {
        "report_version": "1.0",
        "report_scope": "session_private",
        "generated_at": datetime.now(UTC).isoformat(),
        "developer": {
            "display_name": "Alice Dev",
            "timezone": "Asia/Kolkata",
            "bio": "=CMD|'/C calc'!A0",
        },
        "github": {
            "username": "alice-gh",
            "public_repos": 24,
            "followers": 80,
            "following": 12,
            "last_synced_at": datetime.now(UTC).isoformat(),
        },
        "leetcode": {
            "username": "alice-lc",
            "ranking": 9500,
            "total_solved": 210,
            "easy_solved": 100,
            "medium_solved": 85,
            "hard_solved": 25,
            "acceptance_rate": 68.4,
        },
        "activity": {
            "github_total": 120,
            "leetcode_total": 45,
            "total_activity": 165,
            "active_days": 52,
            "current_streak": 7,
            "longest_streak": 18,
            "active_day_ratio": 0.58,
        },
        "insights": [
            {
                "title": "Consistent Multi-Platform Rhythm",
                "category": "consistency",
                "sentiment": "positive",
                "summary": "Maintained regular weekly GitHub + LeetCode cadence.",
            }
        ],
        "coverage": {"notes": ["LeetCode recentSubmissionList covers recent bounded window."]},
    }

    j_bytes, j_mime, j_ext = render_report_bytes(sample, "json")
    assert j_ext == "json" and "application/json" in j_mime
    assert json.loads(j_bytes.decode("utf-8"))["developer"]["display_name"] == "Alice Dev"

    c_bytes, c_mime, c_ext = render_report_bytes(sample, "csv")
    assert c_ext == "csv" and "text/csv" in c_mime
    csv_text = c_bytes.decode("utf-8")
    assert "'=CMD|'/C calc'!A0" in csv_text

    p_bytes, p_mime, p_ext = render_report_bytes(sample, "pdf")
    assert p_ext == "pdf" and p_mime == "application/pdf"
    assert p_bytes.startswith(b"%PDF-1.4")
    assert b"%%EOF" in p_bytes
    assert b"Page 1 of " in p_bytes
    assert b"GITLEE" in p_bytes


@pytest.mark.asyncio
async def test_share_publish_public_projection_regeneration_revocation_and_export() -> None:
    session_repo = _MemSessionRepo()
    session_svc = SessionService(repository=session_repo, cache=None)
    db = AsyncMock()

    async def fake_db():
        yield db

    owner_slug = "alice"
    state: dict[str, object] = {
        "token": None,
        "active": False,
        "vis": ShareVisibilityConfig(),
    }

    class _FakeShareService:
        async def get_share_settings(self, slug: str) -> ShareSettingsResponse:
            assert slug == owner_slug
            return ShareSettingsResponse(
                developer_slug=slug,
                share_token=state["token"] if isinstance(state["token"], str) else None,
                public_path=f"/p/{state['token']}" if state["active"] else None,
                is_active=bool(state["active"]),
                visible_sections=state["vis"],  # type: ignore[arg-type]
            )

        async def publish_or_update(
            self, slug: str, vis: ShareVisibilityConfig
        ) -> ShareSettingsResponse:
            if not state["token"]:
                state["token"] = "tok_public_alpha_123456"
            state["active"] = True
            state["vis"] = vis
            return await self.get_share_settings(slug)

        async def regenerate_token(self, slug: str) -> ShareSettingsResponse:
            state["token"] = "tok_public_beta_789012"
            state["active"] = True
            return await self.get_share_settings(slug)

        async def revoke_share(self, slug: str) -> ShareSettingsResponse:
            state["active"] = False
            return await self.get_share_settings(slug)

        async def get_public_profile(
            self, share_token: str, *, db_session: object
        ) -> PublicDeveloperProfileResponse | None:
            if not state["active"] or share_token != state["token"]:
                return None
            vis: ShareVisibilityConfig = state["vis"]  # type: ignore[assignment]
            return PublicDeveloperProfileResponse(
                share_token=share_token,
                display_name="Alice Dev",
                timezone="Asia/Kolkata",
                avatar_url="https://avatars.githubusercontent.com/u/1" if vis.show_avatar else None,
                bio="Hidden unless approved" if vis.show_bio else None,
                published_sections=vis,
                github=(
                    PublicGitHubSummary(
                        username="alice-gh",
                        profile_url="https://github.com/alice-gh",
                        public_repos=12,
                        followers=40,
                        following=8,
                    )
                    if vis.show_github
                    else None
                ),
                leetcode=(
                    PublicLeetCodeSummary(
                        username="alice-lc",
                        profile_url="https://leetcode.com/u/alice-lc",
                        total_solved=90,
                        easy_solved=40,
                        medium_solved=35,
                        hard_solved=15,
                    )
                    if vis.show_leetcode
                    else None
                ),
                calendar=(
                    PublicCalendarSummary(
                        start_date=date(2026, 12, 1),
                        end_date=date(2026, 12, 20),
                        total_activity=14,
                        active_days=5,
                        current_streak=2,
                        longest_streak=3,
                        days=[
                            PublicCalendarDay(
                                date=date(2026, 12, 20),
                                github_count=3,
                                leetcode_count=1,
                                total_activity=4,
                                activity_type="both",
                                intensity=2,
                            )
                        ],
                    )
                    if vis.show_calendar
                    else None
                ),
                analytics=(
                    PublicAnalyticsSummary(
                        github_total=10,
                        leetcode_total=4,
                        total_activity=14,
                        active_days=5,
                        active_day_ratio=0.25,
                    )
                    if vis.show_analytics
                    else None
                ),
                insights=(
                    [
                        PublicInsightItem(
                            title="Balanced Activity",
                            category="balance",
                            sentiment="positive",
                            summary="Observed GitHub and LeetCode contributions.",
                        )
                    ]
                    if vis.show_insights
                    else []
                ),
                coverage=PublicCoverageNotice(
                    github_connected=vis.show_github, leetcode_connected=vis.show_leetcode
                ),
                generated_at=datetime.now(UTC),
            )

    fake_share = _FakeShareService()
    fake_report = AsyncMock()
    fake_report.build_session_report.return_value = {
        "report_version": "1.0",
        "report_scope": "session_private",
        "generated_at": datetime.now(UTC).isoformat(),
        "developer": {"display_name": "Alice Dev", "timezone": "Asia/Kolkata"},
        "coverage": {"notes": []},
    }

    app.dependency_overrides[get_db_session] = fake_db
    app.dependency_overrides[get_session_service] = lambda: session_svc
    app.dependency_overrides[get_share_service] = lambda: fake_share
    app.dependency_overrides[get_public_share_service] = lambda: fake_share
    app.dependency_overrides[get_report_service] = lambda: fake_report

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            # 1. Create session A and publish share with bio & analytics turned OFF
            await client.post("/api/v1/session")
            raw_token = client.cookies.get("gitlee_session")
            assert raw_token
            _ = hash_session_token(raw_token)

            pub = await client.put(
                "/api/v1/profiles/alice/share",
                json={
                    "visible_sections": {
                        "show_avatar": False,
                        "show_bio": False,
                        "show_github": True,
                        "show_leetcode": True,
                        "show_calendar": True,
                        "show_analytics": False,
                        "show_insights": False,
                    }
                },
            )
            assert pub.status_code == 200
            token_1 = pub.json()["share_token"]
            assert token_1 == "tok_public_alpha_123456"

            # 2. Unauthenticated public fetch returns ONLY whitelisted approved fields
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://localhost:8000"
            ) as anon:
                pub_get = await anon.get(f"/api/v1/public/profiles/{token_1}")
                assert pub_get.status_code == 200
                body = pub_get.json()
                assert body["display_name"] == "Alice Dev"
                assert body["bio"] is None
                assert body["analytics"] is None
                assert body["insights"] == []
                assert "anonymous_session_id" not in body
                assert "slug" not in body

                # Public PDF export succeeds
                pub_pdf = await anon.get(f"/api/v1/public/profiles/{token_1}/export?format=pdf")
                assert pub_pdf.status_code == 200
                assert pub_pdf.content.startswith(b"%PDF-1.4")

            # 3. Regenerating token immediately invalidates old token
            regen = await client.post("/api/v1/profiles/alice/share/regenerate")
            assert regen.status_code == 200
            token_2 = regen.json()["share_token"]
            assert token_2 != token_1
            assert (await client.get(f"/api/v1/public/profiles/{token_1}")).status_code == 404
            assert (await client.get(f"/api/v1/public/profiles/{token_2}")).status_code == 200

            # 4. Revocation immediately returns 404 for public view and public export
            rev = await client.delete("/api/v1/profiles/alice/share")
            assert rev.status_code == 200 and rev.json()["is_active"] is False
            assert (await client.get(f"/api/v1/public/profiles/{token_2}")).status_code == 404
            assert (
                await client.get(f"/api/v1/public/profiles/{token_2}/export?format=json")
            ).status_code == 404

            # 5. Session-scoped PDF export works for session owner
            sess_pdf = await client.get("/api/v1/profiles/alice/export?format=pdf")
            assert sess_pdf.status_code == 200
            assert sess_pdf.headers["cache-control"] == "no-store"
            assert sess_pdf.content.startswith(b"%PDF-1.4")
    finally:
        app.dependency_overrides.clear()
