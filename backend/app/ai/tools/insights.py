from datetime import date

from app.intelligence import IntelligenceService
from app.intelligence.schemas import IntelligenceReportResponse


async def get_developer_insights(
    intelligence_service: IntelligenceService,
    slug: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> IntelligenceReportResponse | None:
    """Allowlisted internal tool wrapping IntelligenceService.get_insights."""
    return await intelligence_service.get_insights(slug, from_date=from_date, to_date=to_date)
