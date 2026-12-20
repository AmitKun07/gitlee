import secrets
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore
from app.intelligence import IntelligenceService
from app.models.share import PublicShare
from app.repositories.analytics import AnalyticsRepository
from app.repositories.exceptions import ProfileNotFoundError
from app.repositories.profile import ProfileRepository
from app.repositories.share import PublicShareRepository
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
from app.services.activity import ActivityService
from app.services.analytics import AnalyticsService


def _generate_share_token() -> str:
    return secrets.token_urlsafe(18)


class ShareService:
    """Manages opt-in revocable public sharing and restricted public data projections."""

    def __init__(
        self,
        *,
        share_repo: PublicShareRepository,
        profile_repo: ProfileRepository,
        activity_service: ActivityService,
        cache: CacheStore | None = None,
        session_scope_id: UUID | None = None,
    ) -> None:
        self._share_repo = share_repo
        self._profile_repo = profile_repo
        self._activity = activity_service
        self._cache = cache
        self._session_scope_id = session_scope_id
        self._ttl = CacheTTL()

    async def _invalidate_public_cache(self, share_token: str | None) -> None:
        if self._cache is not None and share_token:
            await self._cache.delete_pattern(CacheKeys.public_share_pattern(share_token))

    @staticmethod
    def _to_settings_response(slug: str, share: PublicShare | None) -> ShareSettingsResponse:
        if share is None:
            return ShareSettingsResponse(developer_slug=slug, is_active=False)
        visibility = ShareVisibilityConfig.model_validate(share.visible_sections or {})
        return ShareSettingsResponse(
            developer_slug=slug,
            share_token=share.share_token,
            public_path=f"/p/{share.share_token}" if share.is_active else None,
            is_active=share.is_active,
            visible_sections=visibility,
            published_at=share.published_at,
            revoked_at=share.revoked_at,
        )

    async def get_share_settings(self, slug: str) -> ShareSettingsResponse:
        profile = await self._profile_repo.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")
        share = await self._share_repo.get_by_profile_id(profile.id)
        return self._to_settings_response(profile.slug, share)

    async def publish_or_update(
        self,
        slug: str,
        visibility: ShareVisibilityConfig,
    ) -> ShareSettingsResponse:
        profile = await self._profile_repo.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")
        session_id = profile.anonymous_session_id or self._session_scope_id
        if session_id is None:
            raise ProfileNotFoundError("Active session ownership required for public sharing")

        share = await self._share_repo.upsert_share(
            developer_profile_id=profile.id,
            anonymous_session_id=session_id,
            share_token=_generate_share_token(),
            visible_sections=visibility.model_dump(),
        )
        await self._invalidate_public_cache(share.share_token)
        return self._to_settings_response(profile.slug, share)

    async def regenerate_token(self, slug: str) -> ShareSettingsResponse:
        profile = await self._profile_repo.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")
        share = await self._share_repo.get_by_profile_id(profile.id)
        if share is None:
            return await self.publish_or_update(slug, ShareVisibilityConfig())

        old_token = share.share_token
        updated = await self._share_repo.rotate_token(share, new_token=_generate_share_token())
        await self._invalidate_public_cache(old_token)
        await self._invalidate_public_cache(updated.share_token)
        return self._to_settings_response(profile.slug, updated)

    async def revoke_share(self, slug: str) -> ShareSettingsResponse:
        profile = await self._profile_repo.get_by_slug(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")
        share = await self._share_repo.get_by_profile_id(profile.id)
        if share is None:
            return ShareSettingsResponse(developer_slug=profile.slug, is_active=False)
        revoked = await self._share_repo.revoke(share)
        await self._invalidate_public_cache(revoked.share_token)
        return self._to_settings_response(profile.slug, revoked)

    async def get_public_profile(
        self,
        share_token: str,
        *,
        db_session: object,
    ) -> PublicDeveloperProfileResponse | None:
        """Resolve an active share token into a strictly whitelisted public projection."""
        cleaned = share_token.strip()
        if not cleaned or len(cleaned) > 64:
            return None

        cache_key = CacheKeys.public_share(cleaned)
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return PublicDeveloperProfileResponse.model_validate(cached)

        share = await self._share_repo.get_active_by_token(cleaned)
        if share is None or not share.is_active or share.developer_profile is None:
            return None

        dev = share.developer_profile
        vis = ShareVisibilityConfig.model_validate(share.visible_sections or {})
        owner_session_id = share.anonymous_session_id

        # Construct services scoped strictly to the share owner's session
        owner_profile_repo = ProfileRepository(db_session, session_scope_id=owner_session_id)
        owner_activity = ActivityService(
            profile_repo=owner_profile_repo,
            github_activity_repo=self._activity._github_repo,
            leetcode_submission_repo=self._activity._leetcode_repo,
            daily_activity_repo=self._activity._daily_repo,
            github_event_repo=self._activity._github_event_repo,
            cache=None,
        )
        owner_analytics_repo = AnalyticsRepository(db_session, session_scope_id=owner_session_id)
        owner_analytics = AnalyticsService(repository=owner_analytics_repo, cache=None)
        owner_intel = IntelligenceService(
            repository=owner_analytics_repo, analytics_service=owner_analytics, cache=None
        )

        gh_summary = (
            PublicGitHubSummary(
                username=dev.github_profile.username,
                profile_url=dev.github_profile.profile_url,
                public_repos=dev.github_profile.public_repos,
                followers=dev.github_profile.followers,
                following=dev.github_profile.following,
                last_synced_at=dev.github_profile.last_synced_at,
            )
            if (vis.show_github and dev.github_profile is not None)
            else None
        )
        lc_summary = (
            PublicLeetCodeSummary(
                username=dev.leetcode_profile.username,
                profile_url=dev.leetcode_profile.profile_url,
                ranking=dev.leetcode_profile.ranking,
                total_solved=dev.leetcode_profile.total_solved,
                easy_solved=dev.leetcode_profile.easy_solved,
                medium_solved=dev.leetcode_profile.medium_solved,
                hard_solved=dev.leetcode_profile.hard_solved,
                acceptance_rate=dev.leetcode_profile.acceptance_rate,
                last_synced_at=dev.leetcode_profile.last_synced_at,
            )
            if (vis.show_leetcode and dev.leetcode_profile is not None)
            else None
        )

        end_d = date.today()
        start_d = end_d - timedelta(days=180)
        cal_summary = None
        if vis.show_calendar:
            cal = await owner_activity.get_activity_calendar(
                dev.slug, start_date=start_d, end_date=end_d
            )
            streaks = await owner_activity.get_activity_streaks(dev.slug)
            if cal is not None:
                cal_summary = PublicCalendarSummary(
                    start_date=cal.range.start_date or start_d,
                    end_date=cal.range.end_date or end_d,
                    total_activity=cal.summary.total_activity,
                    active_days=cal.summary.active_days,
                    current_streak=streaks.streaks.current_streak if streaks else 0,
                    longest_streak=streaks.streaks.longest_streak if streaks else 0,
                    days=[
                        PublicCalendarDay(
                            date=day.date,
                            github_count=day.github_count,
                            leetcode_count=day.leetcode_count,
                            total_activity=day.total_activity,
                            activity_type=day.activity_type,
                            intensity=day.intensity,
                        )
                        for day in cal.days
                    ],
                )

        analytics_summary = None
        notes: list[str] = []
        if vis.show_analytics:
            overview = await owner_analytics.get_overview(dev.slug)
            if overview is not None:
                analytics_summary = PublicAnalyticsSummary(
                    github_total=overview.activity.github_contributions,
                    leetcode_total=overview.activity.leetcode_submissions,
                    total_activity=overview.activity.total_recorded_contributions,
                    active_days=overview.activity.active_days,
                    active_day_ratio=overview.consistency.active_day_ratio,
                    average_per_active_day=overview.activity.average_per_active_day,
                )
                if overview.coverage.github.limitation:
                    notes.append(overview.coverage.github.limitation)
                if overview.coverage.leetcode.limitation:
                    notes.append(overview.coverage.leetcode.limitation)

        insights_items: list[PublicInsightItem] = []
        if vis.show_insights:
            report = await owner_intel.get_insights(dev.slug)
            if report is not None:
                insights_items = [
                    PublicInsightItem(
                        title=item.title,
                        category=item.category,
                        sentiment=item.sentiment,
                        summary=item.description,
                    )
                    for item in report.insights[:6]
                ]

        projection = PublicDeveloperProfileResponse(
            share_token=share.share_token,
            display_name=dev.display_name,
            timezone=dev.timezone,
            avatar_url=dev.avatar_url if vis.show_avatar else None,
            bio=dev.bio if vis.show_bio else None,
            published_sections=vis,
            github=gh_summary,
            leetcode=lc_summary,
            calendar=cal_summary,
            analytics=analytics_summary,
            insights=insights_items,
            coverage=PublicCoverageNotice(
                github_connected=bool(vis.show_github and dev.github_profile is not None),
                leetcode_connected=bool(vis.show_leetcode and dev.leetcode_profile is not None),
                github_synced_at=(
                    dev.github_profile.last_synced_at
                    if (vis.show_github and dev.github_profile is not None)
                    else None
                ),
                leetcode_synced_at=(
                    dev.leetcode_profile.last_synced_at
                    if (vis.show_leetcode and dev.leetcode_profile is not None)
                    else None
                ),
                notes=list(dict.fromkeys(notes)),
            ),
            generated_at=datetime.now(UTC),
        )

        if self._cache is not None:
            await self._cache.set_json(
                cache_key,
                projection.model_dump(mode="json"),
                ttl_seconds=self._ttl.public_share_seconds,
            )
        return projection
