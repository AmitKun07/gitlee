from datetime import date

from app.schemas.analytics import AnalyticsGitHubResponse
from app.services.analytics import AnalyticsService


async def get_github_analytics(
    analytics_service: AnalyticsService,
    slug: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> AnalyticsGitHubResponse | None:
    """Allowlisted internal tool wrapping AnalyticsService.get_github_analytics."""
    return await analytics_service.get_github_analytics(
        slug, from_date=from_date, to_date=to_date
    )
