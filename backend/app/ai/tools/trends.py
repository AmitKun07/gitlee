from datetime import date

from app.schemas.analytics import AnalyticsConsistencyResponse, AnalyticsTrendsResponse
from app.services.analytics import AnalyticsService


async def get_activity_trends(
    analytics_service: AnalyticsService,
    slug: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> AnalyticsTrendsResponse | None:
    """Allowlisted internal tool wrapping AnalyticsService.get_trends."""
    return await analytics_service.get_trends(slug, from_date=from_date, to_date=to_date)


async def get_consistency_metrics(
    analytics_service: AnalyticsService,
    slug: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> AnalyticsConsistencyResponse | None:
    """Allowlisted internal tool wrapping AnalyticsService.get_consistency."""
    return await analytics_service.get_consistency(slug, from_date=from_date, to_date=to_date)
