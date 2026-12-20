from datetime import date

from app.schemas.analytics import AnalyticsOverviewResponse
from app.services.analytics import AnalyticsService


async def get_developer_analytics(
    analytics_service: AnalyticsService,
    slug: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> AnalyticsOverviewResponse | None:
    """Allowlisted internal tool wrapping AnalyticsService.get_overview."""
    return await analytics_service.get_overview(slug, from_date=from_date, to_date=to_date)
