from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore
from app.core.comparison_metrics import (
    align_time_series,
    compare_numeric_metric,
    detect_coverage_warnings,
)
from app.models.profile import DeveloperProfile
from app.repositories.exceptions import ProfileNotFoundError
from app.repositories.interfaces import ComparisonRepositoryProtocol
from app.schemas.activity import ActivityCoverageSchema
from app.schemas.common import DailyActivityRecord
from app.schemas.comparison import (
    ComparedDeveloperInfo,
    ComparedDevelopersPair,
    ComparisonDataCoverage,
    ComparisonMetric,
    ComparisonMode,
    ComparisonPeriod,
    ComparisonRequest,
    ComparisonResponse,
    ComparisonSections,
    GitHubComparisonSection,
    LeetCodeComparisonSection,
    MetricStatus,
    UnifiedActivityComparisonSection,
)
from app.services.normalization import (
    build_activity_coverage,
    classify_activity_type,
    compute_activity_streaks,
    compute_activity_summary,
)

DEFAULT_COMPARISON_WINDOW_DAYS = 89


@dataclass
class _DeveloperComparisonContext:
    profile: DeveloperProfile
    coverage: ActivityCoverageSchema
    github_daily: dict[date, int]
    leetcode_daily: dict[date, int]
    daily_records_in_range: list[DailyActivityRecord]
    all_daily_records: list[DailyActivityRecord]


class ComparisonService:
    """Orchestrates fair, coverage-aware two-developer comparisons across Gitlee data."""

    def __init__(
        self,
        repository: ComparisonRepositoryProtocol,
        cache: CacheStore | None = None,
        ttl: CacheTTL | None = None,
    ) -> None:
        self._repo = repository
        self._cache = cache
        self._ttl = ttl or CacheTTL()

    def _session_id(self) -> UUID | None:
        val = getattr(self._repo, "session_scope_id", None)
        return val if isinstance(val, UUID) else None

    @staticmethod
    def resolve_period(from_date: date | None, to_date: date | None) -> tuple[date, date]:
        """Resolve inclusive comparison dates, defaulting to the last 90 days UTC."""
        resolved_to = to_date or datetime.now(UTC).date()
        resolved_from = from_date or (resolved_to - timedelta(days=DEFAULT_COMPARISON_WINDOW_DAYS))
        if resolved_from > resolved_to:
            raise ValueError("from_date must be on or before to_date")
        if (resolved_to - resolved_from).days > 731:
            raise ValueError("Comparison date range must not exceed 731 days")
        return resolved_from, resolved_to

    @staticmethod
    def _to_developer_info(profile: DeveloperProfile) -> ComparedDeveloperInfo:
        gh = profile.github_profile
        lc = profile.leetcode_profile
        return ComparedDeveloperInfo(
            slug=profile.slug,
            display_name=profile.display_name,
            timezone=profile.timezone or "UTC",
            avatar_url=profile.avatar_url or (gh.avatar_url if gh else None) or (
                lc.avatar_url if lc else None
            ),
            github_connected=gh is not None,
            github_username=gh.username if gh else None,
            github_last_synced_at=gh.last_synced_at if gh else None,
            leetcode_connected=lc is not None,
            leetcode_username=lc.username if lc else None,
            leetcode_last_synced_at=lc.last_synced_at if lc else None,
        )

    @staticmethod
    def _to_daily_records(rows: list[object]) -> list[DailyActivityRecord]:
        return [
            DailyActivityRecord(
                activity_date=row.activity_date,  # type: ignore[attr-defined]
                github_count=row.github_count,  # type: ignore[attr-defined]
                leetcode_count=row.leetcode_count,  # type: ignore[attr-defined]
                total_activity=row.github_count + row.leetcode_count,  # type: ignore[attr-defined]
                activity_type=classify_activity_type(
                    row.github_count, row.leetcode_count  # type: ignore[attr-defined]
                ),
                timezone=row.timezone,  # type: ignore[attr-defined]
            )
            for row in rows
        ]

    async def _build_context(
        self,
        profile: DeveloperProfile,
        *,
        from_date: date,
        to_date: date,
        include_github: bool,
        include_leetcode: bool,
        include_activity: bool,
    ) -> _DeveloperComparisonContext:
        tz_name = profile.timezone or "UTC"
        gh = profile.github_profile
        lc = profile.leetcode_profile

        gh_bounds = (
            await self._repo.get_github_coverage_bounds(gh.id) if gh is not None else (None, None)
        )
        lc_bounds = (
            await self._repo.get_leetcode_coverage_bounds(lc.id)
            if lc is not None
            else (None, None)
        )

        coverage = build_activity_coverage(
            developer_timezone=tz_name,
            github_connected=gh is not None,
            github_last_synced_at=gh.last_synced_at if gh is not None else None,
            github_bounds=gh_bounds,
            leetcode_connected=lc is not None,
            leetcode_last_synced_at=lc.last_synced_at if lc is not None else None,
            leetcode_bounds=lc_bounds,
            start_date=from_date,
            end_date=to_date,
        )

        github_daily: dict[date, int] = {}
        if include_github and gh is not None:
            github_daily = await self._repo.get_github_daily_totals(gh.id, from_date, to_date)

        leetcode_daily: dict[date, int] = {}
        if include_leetcode and lc is not None:
            leetcode_daily = await self._repo.get_leetcode_daily_submission_counts(
                lc.id, tz_name, from_date, to_date
            )

        daily_in_range: list[DailyActivityRecord] = []
        all_daily: list[DailyActivityRecord] = []
        if include_activity:
            all_rows = await self._repo.list_daily_activities(profile.id)
            all_daily = self._to_daily_records(all_rows)
            daily_in_range = [
                rec for rec in all_daily if from_date <= rec.activity_date <= to_date
            ]

        return _DeveloperComparisonContext(
            profile=profile,
            coverage=coverage,
            github_daily=github_daily,
            leetcode_daily=leetcode_daily,
            daily_records_in_range=daily_in_range,
            all_daily_records=all_daily,
        )

    @staticmethod
    def _gh_snapshot_status(ctx: _DeveloperComparisonContext) -> MetricStatus:
        if ctx.profile.github_profile is None:
            return "not_connected"
        return (
            "available"
            if ctx.profile.github_profile.last_synced_at is not None
            else "insufficient_data"
        )

    @staticmethod
    def _gh_contrib_status(ctx: _DeveloperComparisonContext) -> MetricStatus:
        if ctx.profile.github_profile is None:
            return "not_connected"
        cov = ctx.coverage.github
        if not cov.synced or cov.coverage_start is None:
            return "unavailable"
        return "available" if cov.history_complete else "partial"

    @staticmethod
    def _lc_snapshot_status(ctx: _DeveloperComparisonContext) -> MetricStatus:
        if ctx.profile.leetcode_profile is None:
            return "not_connected"
        return (
            "available"
            if ctx.profile.leetcode_profile.last_synced_at is not None
            else "insufficient_data"
        )

    @staticmethod
    def _lc_submission_status(ctx: _DeveloperComparisonContext) -> MetricStatus:
        if ctx.profile.leetcode_profile is None:
            return "not_connected"
        if not ctx.coverage.leetcode.synced or ctx.coverage.leetcode.coverage_start is None:
            return "insufficient_data"
        return "partial"

    @staticmethod
    def _activity_status(ctx: _DeveloperComparisonContext) -> MetricStatus:
        gh_conn = ctx.coverage.github.connected
        lc_conn = ctx.coverage.leetcode.connected
        if not gh_conn and not lc_conn:
            return "not_connected"
        if not ctx.coverage.github.synced and not ctx.coverage.leetcode.synced:
            return "insufficient_data"
        if (gh_conn and not ctx.coverage.github.history_complete) or (
            lc_conn and not ctx.coverage.leetcode.history_complete
        ):
            return "partial"
        return "available"

    def _build_github_section(
        self,
        ctx_a: _DeveloperComparisonContext,
        ctx_b: _DeveloperComparisonContext,
        from_date: date,
        to_date: date,
    ) -> GitHubComparisonSection:
        gh_a = ctx_a.profile.github_profile
        gh_b = ctx_b.profile.github_profile
        snap_a = self._gh_snapshot_status(ctx_a)
        snap_b = self._gh_snapshot_status(ctx_b)
        contrib_a = self._gh_contrib_status(ctx_a)
        contrib_b = self._gh_contrib_status(ctx_b)

        total_contribs_a = (
            sum(ctx_a.github_daily.values()) if contrib_a in ("available", "partial") else None
        )
        total_contribs_b = (
            sum(ctx_b.github_daily.values()) if contrib_b in ("available", "partial") else None
        )
        active_days_a = (
            sum(1 for v in ctx_a.github_daily.values() if v > 0)
            if contrib_a in ("available", "partial")
            else None
        )
        active_days_b = (
            sum(1 for v in ctx_b.github_daily.values() if v > 0)
            if contrib_b in ("available", "partial")
            else None
        )

        metrics: list[ComparisonMetric] = [
            compare_numeric_metric(
                metric="public_repos",
                label="Public repositories",
                unit="repositories",
                developer_a_value=gh_a.public_repos if gh_a else None,
                developer_b_value=gh_b.public_repos if gh_b else None,
                status_a=snap_a,
                status_b=snap_b,
            ),
            compare_numeric_metric(
                metric="followers",
                label="Followers",
                unit="followers",
                developer_a_value=gh_a.followers if gh_a else None,
                developer_b_value=gh_b.followers if gh_b else None,
                status_a=snap_a,
                status_b=snap_b,
            ),
            compare_numeric_metric(
                metric="following",
                label="Following",
                unit="following",
                developer_a_value=gh_a.following if gh_a else None,
                developer_b_value=gh_b.following if gh_b else None,
                status_a=snap_a,
                status_b=snap_b,
            ),
            compare_numeric_metric(
                metric="recorded_contributions",
                label="Recorded GitHub contributions",
                unit="contributions",
                developer_a_value=total_contribs_a,
                developer_b_value=total_contribs_b,
                status_a=contrib_a,
                status_b=contrib_b,
                explanation=(
                    "Derived from GitHub GraphQL contribution calendar totals "
                    "(excludes public event counts)."
                ),
            ),
            compare_numeric_metric(
                metric="github_active_days",
                label="GitHub active days",
                unit="days",
                developer_a_value=active_days_a,
                developer_b_value=active_days_b,
                status_a=contrib_a,
                status_b=contrib_b,
            ),
        ]

        series = align_time_series(
            from_date=from_date,
            to_date=to_date,
            series_a=ctx_a.github_daily,
            series_b=ctx_b.github_daily,
            covered_a_start=ctx_a.coverage.github.coverage_start,
            covered_a_end=ctx_a.coverage.github.coverage_end,
            covered_b_start=ctx_b.coverage.github.coverage_start,
            covered_b_end=ctx_b.coverage.github.coverage_end,
            connected_a=(
                ctx_a.coverage.github.connected
                and ctx_a.coverage.github.coverage_start is not None
            ),
            connected_b=(
                ctx_b.coverage.github.connected
                and ctx_b.coverage.github.coverage_start is not None
            ),
        )

        notes = [
            "GitHub contribution metrics use GraphQL contribution calendar totals only; "
            "public events are never counted as contributions.",
        ]
        if contrib_a == "unavailable" or contrib_b == "unavailable":
            notes.append(
                "One or both developers lack persisted GitHub contribution calendar records "
                "(GITHUB_TOKEN may be required)."
            )

        return GitHubComparisonSection(metrics=metrics, contribution_series=series, notes=notes)

    def _build_leetcode_section(
        self,
        ctx_a: _DeveloperComparisonContext,
        ctx_b: _DeveloperComparisonContext,
        from_date: date,
        to_date: date,
    ) -> LeetCodeComparisonSection:
        lc_a = ctx_a.profile.leetcode_profile
        lc_b = ctx_b.profile.leetcode_profile
        snap_a = self._lc_snapshot_status(ctx_a)
        snap_b = self._lc_snapshot_status(ctx_b)
        sub_a = self._lc_submission_status(ctx_a)
        sub_b = self._lc_submission_status(ctx_b)

        acc_rate_a = snap_a if (lc_a and lc_a.acceptance_rate is not None) else (
            snap_a if snap_a != "available" else "unavailable"
        )
        acc_rate_b = snap_b if (lc_b and lc_b.acceptance_rate is not None) else (
            snap_b if snap_b != "available" else "unavailable"
        )
        rank_status_a = snap_a if (lc_a and lc_a.ranking is not None) else (
            snap_a if snap_a != "available" else "unavailable"
        )
        rank_status_b = snap_b if (lc_b and lc_b.ranking is not None) else (
            snap_b if snap_b != "available" else "unavailable"
        )
        acc_subs_a = snap_a if (lc_a and lc_a.accepted_submissions is not None) else (
            snap_a if snap_a != "available" else "unavailable"
        )
        acc_subs_b = snap_b if (lc_b and lc_b.accepted_submissions is not None) else (
            snap_b if snap_b != "available" else "unavailable"
        )

        rec_subs_a = sum(ctx_a.leetcode_daily.values()) if sub_a == "partial" else None
        rec_subs_b = sum(ctx_b.leetcode_daily.values()) if sub_b == "partial" else None
        sub_days_a = (
            sum(1 for v in ctx_a.leetcode_daily.values() if v > 0) if sub_a == "partial" else None
        )
        sub_days_b = (
            sum(1 for v in ctx_b.leetcode_daily.values() if v > 0) if sub_b == "partial" else None
        )

        metrics: list[ComparisonMetric] = [
            compare_numeric_metric(
                metric="total_solved",
                label="Total unique problems solved",
                unit="problems",
                developer_a_value=lc_a.total_solved if lc_a else None,
                developer_b_value=lc_b.total_solved if lc_b else None,
                status_a=snap_a,
                status_b=snap_b,
            ),
            compare_numeric_metric(
                metric="easy_solved",
                label="Easy problems solved",
                unit="problems",
                developer_a_value=lc_a.easy_solved if lc_a else None,
                developer_b_value=lc_b.easy_solved if lc_b else None,
                status_a=snap_a,
                status_b=snap_b,
            ),
            compare_numeric_metric(
                metric="medium_solved",
                label="Medium problems solved",
                unit="problems",
                developer_a_value=lc_a.medium_solved if lc_a else None,
                developer_b_value=lc_b.medium_solved if lc_b else None,
                status_a=snap_a,
                status_b=snap_b,
            ),
            compare_numeric_metric(
                metric="hard_solved",
                label="Hard problems solved",
                unit="problems",
                developer_a_value=lc_a.hard_solved if lc_a else None,
                developer_b_value=lc_b.hard_solved if lc_b else None,
                status_a=snap_a,
                status_b=snap_b,
            ),
            compare_numeric_metric(
                metric="ranking",
                label="Global LeetCode ranking",
                unit="rank",
                developer_a_value=lc_a.ranking if lc_a else None,
                developer_b_value=lc_b.ranking if lc_b else None,
                status_a=rank_status_a,
                status_b=rank_status_b,
                higher_is_better=False,
                explanation="Lower ranking number indicates higher global standing on LeetCode.",
            ),
            compare_numeric_metric(
                metric="acceptance_rate",
                label="Overall acceptance rate",
                unit="%",
                developer_a_value=lc_a.acceptance_rate if lc_a else None,
                developer_b_value=lc_b.acceptance_rate if lc_b else None,
                status_a=acc_rate_a,
                status_b=acc_rate_b,
            ),
            compare_numeric_metric(
                metric="accepted_submissions_total",
                label="Cumulative accepted submissions",
                unit="submissions",
                developer_a_value=lc_a.accepted_submissions if lc_a else None,
                developer_b_value=lc_b.accepted_submissions if lc_b else None,
                status_a=acc_subs_a,
                status_b=acc_subs_b,
            ),
            compare_numeric_metric(
                metric="recorded_submissions",
                label="Recorded submissions in period",
                unit="submissions",
                developer_a_value=rec_subs_a,
                developer_b_value=rec_subs_b,
                status_a=sub_a,
                status_b=sub_b,
                explanation=(
                    "Bounded by LeetCode recentSubmissionList (~20 items per sync); "
                    "distinct from unique solved problems."
                ),
            ),
            compare_numeric_metric(
                metric="submission_active_days",
                label="LeetCode active submission days",
                unit="days",
                developer_a_value=sub_days_a,
                developer_b_value=sub_days_b,
                status_a=sub_a,
                status_b=sub_b,
                explanation=(
                    "Derived from bounded recentSubmissionList records in developer-local dates."
                ),
            ),
        ]

        series = align_time_series(
            from_date=from_date,
            to_date=to_date,
            series_a=ctx_a.leetcode_daily,
            series_b=ctx_b.leetcode_daily,
            covered_a_start=ctx_a.coverage.leetcode.coverage_start,
            covered_a_end=ctx_a.coverage.leetcode.coverage_end,
            covered_b_start=ctx_b.coverage.leetcode.coverage_start,
            covered_b_end=ctx_b.coverage.leetcode.coverage_end,
            connected_a=(
                ctx_a.coverage.leetcode.connected
                and ctx_a.coverage.leetcode.coverage_start is not None
            ),
            connected_b=(
                ctx_b.coverage.leetcode.connected
                and ctx_b.coverage.leetcode.coverage_start is not None
            ),
        )

        notes = [
            "Unique solved counts come from LeetCode profile statistics; recorded submission "
            "counts reflect bounded recentSubmissionList history (~20 items per sync).",
            "Unknown problem difficulties are preserved; contest ratings are not fabricated.",
        ]
        return LeetCodeComparisonSection(metrics=metrics, submission_series=series, notes=notes)

    def _build_activity_section(
        self,
        ctx_a: _DeveloperComparisonContext,
        ctx_b: _DeveloperComparisonContext,
        from_date: date,
        to_date: date,
    ) -> UnifiedActivityComparisonSection:
        status_a = self._activity_status(ctx_a)
        status_b = self._activity_status(ctx_b)
        comparable_a = status_a in ("available", "partial")
        comparable_b = status_b in ("available", "partial")

        sum_a = compute_activity_summary(ctx_a.daily_records_in_range) if comparable_a else None
        sum_b = compute_activity_summary(ctx_b.daily_records_in_range) if comparable_b else None
        str_a = (
            compute_activity_streaks(
                ctx_a.all_daily_records,
                timezone_name=ctx_a.profile.timezone or "UTC",
                reference_date=to_date,
            )
            if comparable_a
            else None
        )
        str_b = (
            compute_activity_streaks(
                ctx_b.all_daily_records,
                timezone_name=ctx_b.profile.timezone or "UTC",
                reference_date=to_date,
            )
            if comparable_b
            else None
        )

        metrics: list[ComparisonMetric] = [
            compare_numeric_metric(
                metric="total_activity",
                label="Total recorded activity",
                unit="activities",
                developer_a_value=sum_a.total_activity if sum_a else None,
                developer_b_value=sum_b.total_activity if sum_b else None,
                status_a=status_a,
                status_b=status_b,
            ),
            compare_numeric_metric(
                metric="active_days",
                label="Total active days",
                unit="days",
                developer_a_value=sum_a.active_days if sum_a else None,
                developer_b_value=sum_b.active_days if sum_b else None,
                status_a=status_a,
                status_b=status_b,
            ),
            compare_numeric_metric(
                metric="github_only_days",
                label="GitHub-only active days",
                unit="days",
                developer_a_value=sum_a.github_only_days if sum_a else None,
                developer_b_value=sum_b.github_only_days if sum_b else None,
                status_a=status_a,
                status_b=status_b,
            ),
            compare_numeric_metric(
                metric="leetcode_only_days",
                label="LeetCode-only active days",
                unit="days",
                developer_a_value=sum_a.leetcode_only_days if sum_a else None,
                developer_b_value=sum_b.leetcode_only_days if sum_b else None,
                status_a=status_a,
                status_b=status_b,
            ),
            compare_numeric_metric(
                metric="both_days",
                label="Cross-platform active days",
                unit="days",
                developer_a_value=sum_a.both_days if sum_a else None,
                developer_b_value=sum_b.both_days if sum_b else None,
                status_a=status_a,
                status_b=status_b,
            ),
            compare_numeric_metric(
                metric="average_per_active_day",
                label="Average activity per active day",
                unit="activities/day",
                developer_a_value=sum_a.average_per_active_day if sum_a else None,
                developer_b_value=sum_b.average_per_active_day if sum_b else None,
                status_a="insufficient_data" if (sum_a and sum_a.active_days == 0) else status_a,
                status_b="insufficient_data" if (sum_b and sum_b.active_days == 0) else status_b,
            ),
            compare_numeric_metric(
                metric="current_streak",
                label="Current streak",
                unit="days",
                developer_a_value=str_a.current_streak if str_a else None,
                developer_b_value=str_b.current_streak if str_b else None,
                status_a=status_a,
                status_b=status_b,
                explanation=(
                    "Evaluated in each developer's local timezone from recorded "
                    "DailyActivity rows up to to_date."
                ),
            ),
            compare_numeric_metric(
                metric="longest_streak",
                label="Longest recorded streak",
                unit="days",
                developer_a_value=str_a.longest_streak if str_a else None,
                developer_b_value=str_b.longest_streak if str_b else None,
                status_a=status_a,
                status_b=status_b,
            ),
        ]

        series_a = {r.activity_date: r.total_activity for r in ctx_a.daily_records_in_range}
        series_b = {r.activity_date: r.total_activity for r in ctx_b.daily_records_in_range}

        def _min_cov_start(cov: ActivityCoverageSchema) -> date | None:
            starts = [
                p.coverage_start
                for p in (cov.github, cov.leetcode)
                if p.connected and p.synced and p.coverage_start is not None
            ]
            return min(starts) if starts else None

        def _max_cov_end(cov: ActivityCoverageSchema) -> date | None:
            ends = [
                p.coverage_end
                for p in (cov.github, cov.leetcode)
                if p.connected and p.synced and p.coverage_end is not None
            ]
            return max(ends) if ends else None

        series = align_time_series(
            from_date=from_date,
            to_date=to_date,
            series_a=series_a,
            series_b=series_b,
            covered_a_start=_min_cov_start(ctx_a.coverage),
            covered_a_end=_max_cov_end(ctx_a.coverage),
            covered_b_start=_min_cov_start(ctx_b.coverage),
            covered_b_end=_max_cov_end(ctx_b.coverage),
            connected_a=comparable_a,
            connected_b=comparable_b,
        )

        notes = [
            "Daily activity aggregates persisted GitHub calendar totals and developer-local "
            "LeetCode submission dates without inventing composite developer scores.",
        ]
        return UnifiedActivityComparisonSection(
            metrics=metrics,
            daily_activity_series=series,
            notes=notes,
        )

    async def compare_developers(self, request: ComparisonRequest) -> ComparisonResponse:
        """Compare two persisted developer profiles across the requested mode and period."""
        from_date, to_date = self.resolve_period(request.from_date, request.to_date)
        mode: ComparisonMode = request.mode

        cache_key = CacheKeys.comparison(
            request.developer_a,
            request.developer_b,
            mode,
            from_date.isoformat(),
            to_date.isoformat(),
            session_id=self._session_id(),
        )
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if isinstance(cached, dict):
                return ComparisonResponse.model_validate(cached)

        dev_a, dev_b = await self._repo.get_profiles_pair(request.developer_a, request.developer_b)
        if dev_a is None:
            raise ProfileNotFoundError(f"Developer profile '{request.developer_a}' not found")
        if dev_b is None:
            raise ProfileNotFoundError(f"Developer profile '{request.developer_b}' not found")

        include_github = mode in ("github", "full")
        include_leetcode = mode in ("leetcode", "full")
        include_activity = mode in ("activity", "full")

        ctx_a = await self._build_context(
            dev_a,
            from_date=from_date,
            to_date=to_date,
            include_github=include_github,
            include_leetcode=include_leetcode,
            include_activity=include_activity,
        )
        ctx_b = await self._build_context(
            dev_b,
            from_date=from_date,
            to_date=to_date,
            include_github=include_github,
            include_leetcode=include_leetcode,
            include_activity=include_activity,
        )

        sections = ComparisonSections(
            github=(
                self._build_github_section(ctx_a, ctx_b, from_date, to_date)
                if include_github
                else None
            ),
            leetcode=(
                self._build_leetcode_section(ctx_a, ctx_b, from_date, to_date)
                if include_leetcode
                else None
            ),
            activity=(
                self._build_activity_section(ctx_a, ctx_b, from_date, to_date)
                if include_activity
                else None
            ),
        )

        tz_differ, tz_note, warnings = detect_coverage_warnings(
            slug_a=dev_a.slug,
            slug_b=dev_b.slug,
            tz_a=dev_a.timezone or "UTC",
            tz_b=dev_b.timezone or "UTC",
            cov_a=ctx_a.coverage,
            cov_b=ctx_b.coverage,
        )

        response = ComparisonResponse(
            comparison_id=str(uuid4()),
            mode=mode,
            period=ComparisonPeriod(from_date=from_date, to_date=to_date),
            developers=ComparedDevelopersPair(
                developer_a=self._to_developer_info(dev_a),
                developer_b=self._to_developer_info(dev_b),
            ),
            sections=sections,
            data_coverage=ComparisonDataCoverage(
                developer_a=ctx_a.coverage,
                developer_b=ctx_b.coverage,
                timezones_differ=tz_differ,
                timezone_alignment_note=tz_note,
                coverage_warnings=warnings,
            ),
            generated_at=datetime.now(UTC),
        )

        if self._cache is not None:
            await self._cache.set_json(
                cache_key,
                response.model_dump(mode="json"),
                self._ttl.comparison_seconds,
            )
        return response
