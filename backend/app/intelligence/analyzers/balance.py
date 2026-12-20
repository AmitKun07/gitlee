from dataclasses import dataclass
from typing import Literal

from app.schemas.analytics import AnalyticsPeriod, DevelopmentActivityMetrics

BalanceMode = Literal[
    "both_balanced",
    "github_dominant",
    "leetcode_dominant",
    "single_provider_github",
    "single_provider_leetcode",
    "inactive_or_unsynced",
]


@dataclass(frozen=True, slots=True)
class BalanceSignals:
    """Platform balance metrics comparing GitHub vs LeetCode active days and shares."""

    period_label: str
    github_connected: bool
    leetcode_connected: bool
    active_days: int
    github_only_days: int
    leetcode_only_days: int
    both_days: int
    github_activity_share_pct: float | None
    leetcode_activity_share_pct: float | None
    mode: BalanceMode


def analyze_platform_balance(
    *,
    period: AnalyticsPeriod,
    activity: DevelopmentActivityMetrics,
    github_connected: bool,
    leetcode_connected: bool,
) -> BalanceSignals:
    """Evaluate platform distribution without imposing subjective ability scores."""
    period_label = f"{period.from_date.isoformat()} to {period.to_date.isoformat()}"
    total = activity.total_recorded_contributions
    gh_share = round((activity.github_contributions / total) * 100.0, 2) if total > 0 else None
    lc_share = round((activity.leetcode_submissions / total) * 100.0, 2) if total > 0 else None

    mode: BalanceMode
    if not github_connected and not leetcode_connected or activity.active_days == 0:
        mode = "inactive_or_unsynced"
    elif github_connected and not leetcode_connected:
        mode = "single_provider_github"
    elif leetcode_connected and not github_connected:
        mode = "single_provider_leetcode"
    elif activity.both_days > 0 and gh_share is not None and lc_share is not None:
        if 20.0 <= gh_share <= 80.0 and 20.0 <= lc_share <= 80.0:
            mode = "both_balanced"
        elif gh_share > 80.0:
            mode = "github_dominant"
        else:
            mode = "leetcode_dominant"
    elif gh_share is not None and gh_share >= 80.0:
        mode = "github_dominant"
    elif lc_share is not None and lc_share >= 80.0:
        mode = "leetcode_dominant"
    else:
        mode = "both_balanced"

    return BalanceSignals(
        period_label=period_label,
        github_connected=github_connected,
        leetcode_connected=leetcode_connected,
        active_days=activity.active_days,
        github_only_days=activity.github_only_days,
        leetcode_only_days=activity.leetcode_only_days,
        both_days=activity.both_days,
        github_activity_share_pct=gh_share,
        leetcode_activity_share_pct=lc_share,
        mode=mode,
    )
