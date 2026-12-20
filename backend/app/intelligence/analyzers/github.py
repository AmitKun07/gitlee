from dataclasses import dataclass

from app.schemas.analytics import AnalyticsPeriod, GitHubAnalyticsDetail


@dataclass(frozen=True, slots=True)
class GitHubSignals:
    """Interpreted GitHub activity signals distinguishing contributions from public events."""

    period_label: str
    connected: bool
    contributions_available: bool
    total_contributions: int | None
    active_contribution_days: int | None
    average_daily_contributions: float | None
    recent_events_count: int
    top_event_type: str | None
    top_event_share_pct: float | None
    top_repo_name: str | None
    top_repo_events: int
    active_repo_count: int


def analyze_github(
    *,
    period: AnalyticsPeriod,
    github: GitHubAnalyticsDetail,
) -> GitHubSignals:
    """Extract factual GitHub contribution and repository-event signals."""
    period_label = f"{period.from_date.isoformat()} to {period.to_date.isoformat()}"
    top_event = github.event_type_distribution[0] if github.event_type_distribution else None
    top_repo = github.repository_distribution[0] if github.repository_distribution else None

    return GitHubSignals(
        period_label=period_label,
        connected=github.connected,
        contributions_available=github.contributions_available,
        total_contributions=github.total_contributions,
        active_contribution_days=github.active_contribution_days,
        average_daily_contributions=github.average_daily_contributions,
        recent_events_count=github.recent_events_count,
        top_event_type=top_event.name if top_event else None,
        top_event_share_pct=top_event.percentage if top_event else None,
        top_repo_name=top_repo.name if top_repo else None,
        top_repo_events=top_repo.count if top_repo else 0,
        active_repo_count=len(github.repository_distribution),
    )
