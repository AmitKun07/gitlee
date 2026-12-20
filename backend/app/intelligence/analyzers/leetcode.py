from dataclasses import dataclass

from app.schemas.analytics import AnalyticsPeriod, LeetCodeAnalyticsDetail


@dataclass(frozen=True, slots=True)
class LeetCodeSignals:
    """Interpreted LeetCode solved-difficulty and recent-submission signals."""

    period_label: str
    connected: bool
    total_solved: int
    easy_solved: int
    medium_solved: int
    hard_solved: int
    medium_plus_hard_share_pct: float | None
    easy_share_pct: float | None
    recorded_submissions_in_range: int
    recorded_acceptance_rate_in_range: float | None
    provider_acceptance_rate: float | None
    top_recent_language: str | None
    top_recent_language_pct: float | None


def analyze_leetcode(
    *,
    period: AnalyticsPeriod,
    leetcode: LeetCodeAnalyticsDetail,
) -> LeetCodeSignals:
    """Extract LeetCode problem-solving distribution and recent submission metrics."""
    period_label = f"{period.from_date.isoformat()} to {period.to_date.isoformat()}"
    total_solved = leetcode.total_solved or 0
    easy = leetcode.easy_solved or 0
    medium = leetcode.medium_solved or 0
    hard = leetcode.hard_solved or 0
    classified_total = easy + medium + hard

    med_hard_pct: float | None = None
    easy_pct: float | None = None
    if classified_total > 0:
        med_hard_pct = round(((medium + hard) / classified_total) * 100.0, 2)
        easy_pct = round((easy / classified_total) * 100.0, 2)

    top_lang = (
        leetcode.recorded_language_distribution[0]
        if leetcode.recorded_language_distribution
        else None
    )

    return LeetCodeSignals(
        period_label=period_label,
        connected=leetcode.connected,
        total_solved=total_solved,
        easy_solved=easy,
        medium_solved=medium,
        hard_solved=hard,
        medium_plus_hard_share_pct=med_hard_pct,
        easy_share_pct=easy_pct,
        recorded_submissions_in_range=leetcode.recorded_submissions_in_range,
        recorded_acceptance_rate_in_range=leetcode.recorded_acceptance_rate_in_range,
        provider_acceptance_rate=leetcode.provider_acceptance_rate,
        top_recent_language=top_lang.name if top_lang else None,
        top_recent_language_pct=top_lang.percentage if top_lang else None,
    )
