from datetime import date

from app.schemas.analytics import AnalyticsLeetCodeResponse
from app.services.analytics import AnalyticsService


async def get_leetcode_analytics(
    analytics_service: AnalyticsService,
    slug: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> AnalyticsLeetCodeResponse | None:
    """Allowlisted internal tool wrapping AnalyticsService.get_leetcode_analytics."""
    return await analytics_service.get_leetcode_analytics(
        slug, from_date=from_date, to_date=to_date
    )
