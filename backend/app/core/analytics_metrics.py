from collections import defaultdict
from datetime import date, timedelta

from app.schemas.activity import ActivityCoverageSchema
from app.schemas.analytics import (
    ActivityGapItem,
    AnalyticsMetricDefinition,
    ConsistencyMetrics,
    DailyTrendPoint,
    DataAvailabilityItem,
    DevelopmentActivityMetrics,
    MonthlyDistributionItem,
    NamedCountItem,
    WeekdayDistributionItem,
    WeeklyTrendPoint,
)
from app.schemas.common import DailyActivityRecord
from app.schemas.profile import DeveloperProfileResponse
from app.services.normalization import (
    calculate_activity_intensity,
    classify_activity_type,
    compute_activity_streaks,
    compute_activity_summary,
)

WEEKDAY_LABELS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

ANALYTICS_METRIC_DEFINITIONS: tuple[AnalyticsMetricDefinition, ...] = (
    AnalyticsMetricDefinition(
        key="total_recorded_contributions",
        label="Total Recorded Activity",
        category="activity",
        formula=(
            "sum(github_count + leetcode_count) over persisted "
            "daily_activities in [from_date, to_date]"
        ),
        source="daily_activities",
        unit="events",
        coverage_requirement="At least one connected and synchronized provider in window",
        missing_data_handling=(
            "Missing provider contributes 0 only when another synced provider defines "
            "daily totals; returns 0 with unavailable metadata when unsynced."
        ),
        interpretation="contextual",
    ),
    AnalyticsMetricDefinition(
        key="active_days",
        label="Active Days",
        category="activity",
        formula="count(day in [from_date, to_date] where total_activity > 0)",
        source="daily_activities",
        unit="days",
        coverage_requirement="At least one synchronized provider in period",
        missing_data_handling=(
            "Unrecorded or unsynced days are excluded rather than assumed active."
        ),
        interpretation="higher_is_better",
    ),
    AnalyticsMetricDefinition(
        key="daily_average_over_coverage",
        label="Daily Average (Observed Coverage)",
        category="activity",
        formula="total_recorded_contributions_in_coverage / observed_coverage_days",
        source="daily_activities + provider coverage bounds",
        unit="events/day",
        coverage_requirement="observed_coverage_days > 0",
        missing_data_handling=(
            "Returns null when no synchronized provider coverage intersects "
            "the requested period."
        ),
        interpretation="contextual",
    ),
    AnalyticsMetricDefinition(
        key="active_day_ratio",
        label="Active Day Ratio",
        category="consistency",
        formula="active_days_in_coverage / observed_coverage_days",
        source="daily_activities + provider coverage bounds",
        unit="ratio (0..1)",
        coverage_requirement="observed_coverage_days > 0",
        missing_data_handling=(
            "Returns null when coverage bounds do not intersect the requested period; "
            "never counts unknown history as inactive."
        ),
        interpretation="higher_is_better",
    ),
    AnalyticsMetricDefinition(
        key="weekly_consistency_ratio",
        label="Weekly Consistency",
        category="consistency",
        formula="active_weeks_in_coverage / observed_weeks_in_coverage",
        source="daily_activities (ISO Monday-Sunday buckets inside observed coverage)",
        unit="ratio (0..1)",
        coverage_requirement="observed_weeks > 0",
        missing_data_handling="Returns null when no observed coverage weeks exist in window.",
        interpretation="higher_is_better",
    ),
    AnalyticsMetricDefinition(
        key="monthly_consistency_ratio",
        label="Monthly Consistency",
        category="consistency",
        formula="active_months_in_coverage / observed_months_in_coverage",
        source="daily_activities (calendar YYYY-MM months inside observed coverage)",
        unit="ratio (0..1)",
        coverage_requirement="observed_months > 0",
        missing_data_handling="Returns null when no observed coverage months exist in window.",
        interpretation="higher_is_better",
    ),
    AnalyticsMetricDefinition(
        key="longest_inactivity_gap_days",
        label="Longest Inactivity Gap (Known Coverage)",
        category="consistency",
        formula="max contiguous zero-activity run strictly inside [observed_start, observed_end]",
        source="daily_activities + provider coverage bounds",
        unit="days",
        coverage_requirement="observed_coverage_days > 0",
        missing_data_handling=(
            "Returns null outside observed coverage so unsynchronized history "
            "is never reported as an inactivity gap."
        ),
        interpretation="lower_is_better",
    ),
    AnalyticsMetricDefinition(
        key="github_contributions",
        label="GitHub Contributions",
        category="github",
        formula=(
            "sum(contribution_count) where contribution_type == 'total' "
            "in [from_date, to_date]"
        ),
        source="github_activities (GitHub GraphQL contribution calendar)",
        unit="contributions",
        coverage_requirement=(
            "Connected GitHub account synced with contribution calendar access (GITHUB_TOKEN)"
        ),
        missing_data_handling=(
            "Returns null when GitHub is disconnected or contribution calendar "
            "has no synced rows."
        ),
        interpretation="contextual",
    ),
    AnalyticsMetricDefinition(
        key="github_public_events",
        label="GitHub Recent Public Events",
        category="github",
        formula="count(github_events) in UTC window mapped from developer local period",
        source="github_events (GitHub public Events API)",
        unit="events",
        coverage_requirement="Connected GitHub account with synced public events",
        missing_data_handling=(
            "Public events represent a bounded recent stream (~30-90 events) "
            "and are never summed into calendar contributions."
        ),
        interpretation="contextual",
    ),
    AnalyticsMetricDefinition(
        key="leetcode_total_solved",
        label="LeetCode Total Solved Problems",
        category="leetcode",
        formula="provider cumulative solved count reported by LeetCode user profile statistics",
        source="leetcode_profiles",
        unit="problems",
        coverage_requirement="Connected and synchronized LeetCode profile",
        missing_data_handling=(
            "Returns null when LeetCode is not connected; never inferred from "
            "submission history."
        ),
        interpretation="higher_is_better",
    ),
    AnalyticsMetricDefinition(
        key="leetcode_recorded_acceptance_rate",
        label="LeetCode Recorded Submission Acceptance Rate",
        category="leetcode",
        formula="(recorded_accepted_submissions / recorded_submissions_in_range) * 100",
        source="leetcode_submissions",
        unit="percent",
        coverage_requirement=(
            "At least one recorded submission in window; bounded by "
            "recentSubmissionList (~20 items/sync)"
        ),
        missing_data_handling=(
            "Returns null when zero recorded submissions exist in range; "
            "kept separate from provider lifetime acceptance_rate."
        ),
        interpretation="contextual",
    ),
)


def get_metric_definitions(
    categories: tuple[str, ...] | None = None,
) -> list[AnalyticsMetricDefinition]:
    """Return centralized metric definitions optionally filtered by category."""
    if categories is None:
        return list(ANALYTICS_METRIC_DEFINITIONS)
    allowed = set(categories)
    return [item for item in ANALYTICS_METRIC_DEFINITIONS if item.category in allowed]


def build_data_availability_matrix(
    *,
    profile: DeveloperProfileResponse,
    coverage: ActivityCoverageSchema,
    github_events_count: int,
    leetcode_submissions_count: int,
) -> list[DataAvailabilityItem]:
    """Construct the factual data availability matrix for a developer profile."""
    gh_cov = coverage.github
    lc_cov = coverage.leetcode

    if not gh_cov.connected:
        gh_contrib_item = DataAvailabilityItem(
            domain="GitHub contributions",
            available_source="github_activities",
            status="not_connected",
            historical_coverage="None",
            limitation="No GitHub account linked to this Gitlee profile.",
        )
        gh_event_item = DataAvailabilityItem(
            domain="GitHub public events",
            available_source="github_events",
            status="not_connected",
            historical_coverage="None",
            limitation="No GitHub account linked to this Gitlee profile.",
        )
    else:
        gh_range = (
            f"{gh_cov.coverage_start.isoformat()} to {gh_cov.coverage_end.isoformat()}"
            if gh_cov.coverage_start and gh_cov.coverage_end
            else "No daily contribution calendar synced"
        )
        gh_contrib_item = DataAvailabilityItem(
            domain="GitHub contributions",
            available_source="github_activities (contribution_type='total')",
            status="available" if gh_cov.synced else "unavailable",
            historical_coverage=gh_range,
            limitation=gh_cov.limitation,
        )
        gh_event_item = DataAvailabilityItem(
            domain="GitHub public events",
            available_source="github_events",
            status="available" if github_events_count > 0 else "partial",
            historical_coverage=f"{github_events_count} persisted recent public events in period",
            limitation=(
                "GitHub public Events API exposes only a bounded recent window "
                "and is distinct from contribution calendar counts."
            ),
        )

    lang_item = DataAvailabilityItem(
        domain="GitHub programming languages",
        available_source="Not persisted",
        status="not_connected" if not gh_cov.connected else "unavailable",
        historical_coverage="Unavailable",
        limitation=(
            "GitHub repository language statistics are not persisted in the "
            "current Gitlee schema and are never fabricated."
        ),
    )

    if not lc_cov.connected:
        lc_sub_item = DataAvailabilityItem(
            domain="LeetCode submissions & recent languages",
            available_source="leetcode_submissions",
            status="not_connected",
            historical_coverage="None",
            limitation="No LeetCode account linked to this Gitlee profile.",
        )
        lc_stats_item = DataAvailabilityItem(
            domain="LeetCode solved statistics & difficulty",
            available_source="leetcode_profiles",
            status="not_connected",
            historical_coverage="None",
            limitation="No LeetCode account linked to this Gitlee profile.",
        )
    else:
        lc_range = (
            f"{lc_cov.coverage_start.isoformat()} to {lc_cov.coverage_end.isoformat()}"
            if lc_cov.coverage_start and lc_cov.coverage_end
            else "No submissions synced yet"
        )
        lc_sub_item = DataAvailabilityItem(
            domain="LeetCode submissions & recent languages",
            available_source="leetcode_submissions",
            status="partial" if lc_cov.synced else "unavailable",
            historical_coverage=f"{lc_range} ({leetcode_submissions_count} in period)",
            limitation=lc_cov.limitation
            or "Public recentSubmissionList covers only recent submissions (~20 latest per sync).",
        )
        lc_profile = profile.leetcode_profile
        lc_stats_item = DataAvailabilityItem(
            domain="LeetCode solved statistics & difficulty",
            available_source="leetcode_profiles",
            status="available" if lc_profile and lc_profile.last_synced_at else "unavailable",
            historical_coverage="Cumulative profile totals at last sync",
            limitation=(
                "Aggregate solved counts (Easy/Medium/Hard) do not provide per-day "
                "solve dates; unknown submission difficulties remain labeled 'unknown'."
            ),
        )

    unified_status: str = (
        "not_connected"
        if not gh_cov.connected and not lc_cov.connected
        else (
            "partial"
            if (gh_cov.connected and not gh_cov.synced)
            or (lc_cov.connected and lc_cov.synced and not gh_cov.synced)
            or (lc_cov.connected and gh_cov.connected and gh_cov.synced)
            else "available"
        )
    )
    if not gh_cov.connected and not lc_cov.connected:
        unified_status = "not_connected"
    elif not gh_cov.synced and not lc_cov.synced:
        unified_status = "unavailable"
    elif lc_cov.connected and lc_cov.synced:
        unified_status = "partial"
    else:
        unified_status = "available"

    unified_item = DataAvailabilityItem(
        domain="Unified daily activity",
        available_source="daily_activities",
        status=unified_status,  # type: ignore[arg-type]
        historical_coverage=f"Developer timezone {profile.timezone}",
        limitation=(
            "Unified totals combine available synced GitHub calendar counts and "
            "bounded LeetCode submissions without inventing unknown history."
        ),
    )

    return [
        gh_contrib_item,
        gh_event_item,
        lang_item,
        lc_sub_item,
        lc_stats_item,
        unified_item,
    ]


def resolve_observed_coverage_bounds(
    coverage: ActivityCoverageSchema,
    from_date: date,
    to_date: date,
) -> tuple[date, date] | None:
    """Return [obs_start, obs_end] where synced provider history intersects [from_date, to_date]."""
    starts: list[date] = []
    ends: list[date] = []
    for item in (coverage.github, coverage.leetcode):
        if item.connected and item.synced and item.coverage_start and item.coverage_end:
            starts.append(item.coverage_start)
            ends.append(item.coverage_end)

    if not starts or not ends:
        return None

    obs_start = max(from_date, min(starts))
    obs_end = min(to_date, max(ends))
    if obs_start > obs_end:
        return None
    return obs_start, obs_end


def build_daily_trends(
    records: list[DailyActivityRecord],
    from_date: date,
    to_date: date,
) -> list[DailyTrendPoint]:
    """Build a contiguous daily chronological series across [from_date, to_date]."""
    by_date = {r.activity_date: r for r in records}
    total_days = (to_date - from_date).days + 1
    points: list[DailyTrendPoint] = []
    for offset in range(total_days):
        day = from_date + timedelta(days=offset)
        rec = by_date.get(day)
        gh = rec.github_count if rec else 0
        lc = rec.leetcode_count if rec else 0
        total = gh + lc
        points.append(
            DailyTrendPoint(
                date=day,
                github_count=gh,
                leetcode_count=lc,
                total_activity=total,
                activity_type=classify_activity_type(gh, lc),
                intensity=calculate_activity_intensity(total),
            )
        )
    return points


def build_weekly_trends(
    records: list[DailyActivityRecord],
    from_date: date,
    to_date: date,
) -> list[WeeklyTrendPoint]:
    """Aggregate activity into Monday-Sunday weeks covering [from_date, to_date]."""
    by_date = {r.activity_date: r for r in records}
    first_monday = from_date - timedelta(days=from_date.weekday())
    last_monday = to_date - timedelta(days=to_date.weekday())

    weeks: list[WeeklyTrendPoint] = []
    cursor = first_monday
    while cursor <= last_monday:
        week_start = max(cursor, from_date)
        week_end = min(cursor + timedelta(days=6), to_date)
        gh_sum = 0
        lc_sum = 0
        active_days = 0
        day = week_start
        while day <= week_end:
            rec = by_date.get(day)
            if rec is not None:
                gh_sum += rec.github_count
                lc_sum += rec.leetcode_count
                if rec.total_activity > 0:
                    active_days += 1
            day += timedelta(days=1)
        weeks.append(
            WeeklyTrendPoint(
                week_start=week_start,
                week_end=week_end,
                github_count=gh_sum,
                leetcode_count=lc_sum,
                total_activity=gh_sum + lc_sum,
                active_days=active_days,
            )
        )
        cursor += timedelta(days=7)
    return weeks


def build_weekday_distribution(
    records: list[DailyActivityRecord],
    from_date: date,
    to_date: date,
) -> list[WeekdayDistributionItem]:
    """Aggregate recorded activity across Monday..Sunday within [from_date, to_date]."""
    buckets: dict[int, list[int]] = {wd: [0, 0, 0] for wd in range(7)}  # gh, lc, active_days
    for rec in records:
        if not (from_date <= rec.activity_date <= to_date):
            continue
        wd = rec.activity_date.weekday()
        buckets[wd][0] += rec.github_count
        buckets[wd][1] += rec.leetcode_count
        if rec.total_activity > 0:
            buckets[wd][2] += 1

    return [
        WeekdayDistributionItem(
            weekday=wd,
            label=WEEKDAY_LABELS[wd],
            github_count=buckets[wd][0],
            leetcode_count=buckets[wd][1],
            total_activity=buckets[wd][0] + buckets[wd][1],
            active_days=buckets[wd][2],
        )
        for wd in range(7)
    ]


def build_monthly_distribution(
    records: list[DailyActivityRecord],
    from_date: date,
    to_date: date,
) -> list[MonthlyDistributionItem]:
    """Aggregate recorded activity across every YYYY-MM month intersecting [from_date, to_date]."""
    months_ordered: list[str] = []
    seen_months: set[str] = set()
    cursor = date(from_date.year, from_date.month, 1)
    end_month = date(to_date.year, to_date.month, 1)
    while cursor <= end_month:
        key = f"{cursor.year:04d}-{cursor.month:02d}"
        months_ordered.append(key)
        seen_months.add(key)
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)

    buckets: dict[str, list[int]] = {m: [0, 0, 0] for m in months_ordered}
    for rec in records:
        if not (from_date <= rec.activity_date <= to_date):
            continue
        key = f"{rec.activity_date.year:04d}-{rec.activity_date.month:02d}"
        if key not in seen_months:
            continue
        buckets[key][0] += rec.github_count
        buckets[key][1] += rec.leetcode_count
        if rec.total_activity > 0:
            buckets[key][2] += 1

    return [
        MonthlyDistributionItem(
            month=key,
            github_count=buckets[key][0],
            leetcode_count=buckets[key][1],
            total_activity=buckets[key][0] + buckets[key][1],
            active_days=buckets[key][2],
        )
        for key in months_ordered
    ]


def compute_development_activity_metrics(
    *,
    records: list[DailyActivityRecord],
    monthly_distribution: list[MonthlyDistributionItem],
    coverage: ActivityCoverageSchema,
    from_date: date,
    to_date: date,
) -> DevelopmentActivityMetrics:
    """Compute unified activity totals, averages, peaks, and platform day breakdown."""
    in_range = [r for r in records if from_date <= r.activity_date <= to_date]
    summary = compute_activity_summary(in_range)
    obs = resolve_observed_coverage_bounds(coverage, from_date, to_date)

    observed_coverage_days = 0
    inactive_days_cov: int | None = None
    daily_avg_cov: float | None = None
    weekly_avg: float | None = None
    monthly_avg: float | None = None

    if obs is not None:
        obs_start, obs_end = obs
        observed_coverage_days = (obs_end - obs_start).days + 1
        cov_records = [r for r in in_range if obs_start <= r.activity_date <= obs_end]
        cov_active_days = sum(1 for r in cov_records if r.total_activity > 0)
        cov_total = sum(r.total_activity for r in cov_records)
        inactive_days_cov = max(observed_coverage_days - cov_active_days, 0)
        daily_avg_cov = round(cov_total / observed_coverage_days, 2)
        weekly_avg = round(cov_total / (observed_coverage_days / 7.0), 2)
        monthly_avg = round(cov_total / (observed_coverage_days / 30.0), 2)

    most_active_month: str | None = None
    most_active_month_count = 0
    for item in monthly_distribution:
        if item.total_activity > most_active_month_count:
            most_active_month_count = item.total_activity
            most_active_month = item.month

    return DevelopmentActivityMetrics(
        total_recorded_contributions=summary.total_activity,
        github_contributions=summary.github_total,
        leetcode_submissions=summary.leetcode_total,
        active_days=summary.active_days,
        inactive_days_within_coverage=inactive_days_cov,
        observed_coverage_days=observed_coverage_days,
        daily_average_over_coverage=daily_avg_cov,
        average_per_active_day=summary.average_per_active_day,
        weekly_average=weekly_avg,
        monthly_average=monthly_avg,
        most_active_day=summary.most_active_date,
        most_active_day_count=summary.most_active_count,
        most_active_month=most_active_month,
        most_active_month_count=most_active_month_count,
        github_only_days=summary.github_only_days,
        leetcode_only_days=summary.leetcode_only_days,
        both_days=summary.both_days,
    )


def compute_consistency_metrics(
    *,
    records_in_range: list[DailyActivityRecord],
    all_records: list[DailyActivityRecord],
    coverage: ActivityCoverageSchema,
    from_date: date,
    to_date: date,
    reference_date: date,
) -> ConsistencyMetrics:
    """Compute streaks, coverage-scoped active ratios, week/month consistency, and gaps."""
    streaks = compute_activity_streaks(all_records, reference_date=reference_date)
    obs = resolve_observed_coverage_bounds(coverage, from_date, to_date)

    if obs is None:
        return ConsistencyMetrics(
            current_streak=streaks.current_streak,
            longest_streak=streaks.longest_streak,
            github_longest_streak=streaks.github_longest_streak,
            leetcode_longest_streak=streaks.leetcode_longest_streak,
            observed_coverage_days=0,
            active_days_in_coverage=0,
            inactive_days_in_coverage=None,
            active_day_ratio=None,
            weekly_consistency_ratio=None,
            monthly_consistency_ratio=None,
            active_weeks=0,
            observed_weeks=0,
            consecutive_active_weeks=0,
            max_consecutive_active_weeks=0,
            active_months=0,
            observed_months=0,
            longest_inactivity_gap_days=None,
            gaps=[],
        )

    obs_start, obs_end = obs
    observed_days = (obs_end - obs_start).days + 1
    active_dates = {
        r.activity_date
        for r in records_in_range
        if obs_start <= r.activity_date <= obs_end and r.total_activity > 0
    }
    active_days_count = len(active_dates)
    inactive_days_count = max(observed_days - active_days_count, 0)
    active_day_ratio = round(active_days_count / observed_days, 4)

    # Weekly consistency over observed weeks
    cov_weeks = build_weekly_trends(records_in_range, obs_start, obs_end)
    observed_weeks = len(cov_weeks)
    active_weeks = sum(1 for w in cov_weeks if w.active_days > 0)
    weekly_ratio = round(active_weeks / observed_weeks, 4) if observed_weeks > 0 else None

    max_consec_weeks = 0
    running_weeks = 0
    for w in cov_weeks:
        if w.active_days > 0:
            running_weeks += 1
            max_consec_weeks = max(max_consec_weeks, running_weeks)
        else:
            running_weeks = 0
    consecutive_active_weeks = running_weeks

    # Monthly consistency over observed months
    cov_months = build_monthly_distribution(records_in_range, obs_start, obs_end)
    observed_months = len(cov_months)
    active_months = sum(1 for m in cov_months if m.active_days > 0)
    monthly_ratio = round(active_months / observed_months, 4) if observed_months > 0 else None

    # Inactivity gaps strictly inside [obs_start, obs_end]
    gaps: list[ActivityGapItem] = []
    gap_start: date | None = None
    for offset in range(observed_days):
        day = obs_start + timedelta(days=offset)
        if day not in active_dates:
            if gap_start is None:
                gap_start = day
        else:
            if gap_start is not None:
                gap_end = day - timedelta(days=1)
                gaps.append(
                    ActivityGapItem(
                        start_date=gap_start,
                        end_date=gap_end,
                        days=(gap_end - gap_start).days + 1,
                    )
                )
                gap_start = None
    if gap_start is not None:
        gaps.append(
            ActivityGapItem(
                start_date=gap_start,
                end_date=obs_end,
                days=(obs_end - gap_start).days + 1,
            )
        )

    longest_gap = max((g.days for g in gaps), default=0)

    return ConsistencyMetrics(
        current_streak=streaks.current_streak,
        longest_streak=streaks.longest_streak,
        github_longest_streak=streaks.github_longest_streak,
        leetcode_longest_streak=streaks.leetcode_longest_streak,
        observed_coverage_days=observed_days,
        active_days_in_coverage=active_days_count,
        inactive_days_in_coverage=inactive_days_count,
        active_day_ratio=active_day_ratio,
        weekly_consistency_ratio=weekly_ratio,
        monthly_consistency_ratio=monthly_ratio,
        active_weeks=active_weeks,
        observed_weeks=observed_weeks,
        consecutive_active_weeks=consecutive_active_weeks,
        max_consecutive_active_weeks=max_consec_weeks,
        active_months=active_months,
        observed_months=observed_months,
        longest_inactivity_gap_days=longest_gap,
        gaps=gaps,
    )


def build_named_distribution(
    counts: dict[str, int], *, limit: int | None = None
) -> list[NamedCountItem]:
    """Convert raw name -> count mapping into sorted NamedCountItem list with percentages."""
    filtered = {k: v for k, v in counts.items() if v > 0}
    total = sum(filtered.values())
    if total == 0:
        return []
    ordered = sorted(filtered.items(), key=lambda pair: (-pair[1], pair[0]))
    if limit is not None:
        ordered = ordered[:limit]
    return [
        NamedCountItem(
            name=name,
            count=count,
            percentage=round((count / total) * 100.0, 2),
        )
        for name, count in ordered
    ]


def build_provider_weekly_series(
    daily_counts: dict[date, int],
    from_date: date,
    to_date: date,
    *,
    provider: str,
) -> list[WeeklyTrendPoint]:
    """Aggregate a single provider's daily counts into Monday-Sunday WeeklyTrendPoints."""
    records = defaultdict(int, daily_counts)
    first_monday = from_date - timedelta(days=from_date.weekday())
    last_monday = to_date - timedelta(days=to_date.weekday())
    weeks: list[WeeklyTrendPoint] = []
    cursor = first_monday
    while cursor <= last_monday:
        week_start = max(cursor, from_date)
        week_end = min(cursor + timedelta(days=6), to_date)
        provider_sum = 0
        active_days = 0
        day = week_start
        while day <= week_end:
            val = records.get(day, 0)
            if val > 0:
                provider_sum += val
                active_days += 1
            day += timedelta(days=1)
        gh_val = provider_sum if provider == "github" else 0
        lc_val = provider_sum if provider == "leetcode" else 0
        weeks.append(
            WeeklyTrendPoint(
                week_start=week_start,
                week_end=week_end,
                github_count=gh_val,
                leetcode_count=lc_val,
                total_activity=provider_sum,
                active_days=active_days,
            )
        )
        cursor += timedelta(days=7)
    return weeks
