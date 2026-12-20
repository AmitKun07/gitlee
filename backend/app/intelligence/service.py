from datetime import date
from uuid import UUID

from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore
from app.intelligence.engine import IntelligenceEngine
from app.intelligence.schemas import DevelopmentProfileResponse, IntelligenceReportResponse
from app.repositories.interfaces import AnalyticsRepositoryProtocol
from app.services.analytics.service import AnalyticsService


class IntelligenceService:
    """Service orchestrating rule-based insights, period trends, and Redis caching."""

    def __init__(
        self,
        repository: AnalyticsRepositoryProtocol,
        analytics_service: AnalyticsService | None = None,
        engine: IntelligenceEngine | None = None,
        cache: CacheStore | None = None,
        ttl: CacheTTL | None = None,
    ) -> None:
        self._repo = repository
        self._ttl = ttl or CacheTTL()
        self._cache = cache
        self._analytics = analytics_service or AnalyticsService(
            repository=repository,
            cache=cache,
            ttl=self._ttl,
        )
        self._engine = engine or IntelligenceEngine()

    def _session_id(self) -> UUID | None:
        val = getattr(self._repo, "session_scope_id", None)
        return val if isinstance(val, UUID) else None

    async def get_insights(
        self,
        slug: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> IntelligenceReportResponse | None:
        """Compute or retrieve cached rule-based intelligence insights for a developer."""
        normalized_slug = slug.strip().lower()
        profile = await self._repo.get_developer_by_slug(normalized_slug)
        if profile is None:
            return None

        tz_name = profile.timezone or "UTC"
        period = AnalyticsService.resolve_period(from_date, to_date, timezone_name=tz_name)
        sid = self._session_id()
        cache_key = CacheKeys.intelligence_insights(
            normalized_slug,
            period.from_date.isoformat(),
            period.to_date.isoformat(),
            session_id=sid,
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return IntelligenceReportResponse.model_validate(cached)

        overview = await self._analytics.get_overview(
            normalized_slug,
            from_date=period.from_date,
            to_date=period.to_date,
        )
        if overview is None:
            return None

        all_rows = await self._repo.list_daily_activities(profile.id)
        all_records = AnalyticsService._to_daily_records(all_rows)
        report, dev_profile = self._engine.evaluate(
            overview=overview,
            all_records=all_records,
        )

        if self._cache is not None:
            await self._cache.set_json(
                cache_key, report.model_dump(mode="json"), self._ttl.intelligence_seconds
            )
            profile_cache_key = CacheKeys.intelligence_profile(
                normalized_slug,
                period.from_date.isoformat(),
                period.to_date.isoformat(),
                session_id=sid,
            )
            await self._cache.set_json(
                profile_cache_key,
                dev_profile.model_dump(mode="json"),
                self._ttl.intelligence_seconds,
            )
        return report

    async def get_development_profile(
        self,
        slug: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> DevelopmentProfileResponse | None:
        """Compute or retrieve cached multi-dimensional developer intelligence profile."""
        normalized_slug = slug.strip().lower()
        profile = await self._repo.get_developer_by_slug(normalized_slug)
        if profile is None:
            return None

        tz_name = profile.timezone or "UTC"
        period = AnalyticsService.resolve_period(from_date, to_date, timezone_name=tz_name)
        sid = self._session_id()
        cache_key = CacheKeys.intelligence_profile(
            normalized_slug,
            period.from_date.isoformat(),
            period.to_date.isoformat(),
            session_id=sid,
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                return DevelopmentProfileResponse.model_validate(cached)

        overview = await self._analytics.get_overview(
            normalized_slug,
            from_date=period.from_date,
            to_date=period.to_date,
        )
        if overview is None:
            return None

        all_rows = await self._repo.list_daily_activities(profile.id)
        all_records = AnalyticsService._to_daily_records(all_rows)
        report, dev_profile = self._engine.evaluate(
            overview=overview,
            all_records=all_records,
        )

        if self._cache is not None:
            await self._cache.set_json(
                cache_key, dev_profile.model_dump(mode="json"), self._ttl.intelligence_seconds
            )
            insights_cache_key = CacheKeys.intelligence_insights(
                normalized_slug,
                period.from_date.isoformat(),
                period.to_date.isoformat(),
                session_id=sid,
            )
            await self._cache.set_json(
                insights_cache_key,
                report.model_dump(mode="json"),
                self._ttl.intelligence_seconds,
            )
        return dev_profile
