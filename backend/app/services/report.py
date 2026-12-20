import csv
import io
import json
from datetime import UTC, datetime
from typing import Any

from app.intelligence import IntelligenceService
from app.repositories.exceptions import ProfileNotFoundError
from app.schemas.share import PublicDeveloperProfileResponse, ReportFormat
from app.services.activity import ActivityService
from app.services.analytics import AnalyticsService
from app.services.profile import ProfileService
from app.services.report_pdf import build_developer_report_pdf


def _sanitize_csv_cell(value: object) -> str:
    """Prevent spreadsheet CSV formula injection by prefixing risky leading characters."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{text}"
    return text


def render_report_json(report: dict[str, Any]) -> bytes:
    return (json.dumps(report, indent=2, default=str) + "\n").encode("utf-8")


def render_report_csv(report: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["section", "metric", "value", "detail"])

    dev = report.get("developer") or {}
    for k in ("display_name", "timezone", "bio"):
        if k in dev and dev[k] is not None:
            writer.writerow(["developer", k, _sanitize_csv_cell(dev[k]), ""])

    gh = report.get("github")
    if isinstance(gh, dict):
        for k in ("username", "public_repos", "followers", "following", "last_synced_at"):
            writer.writerow(["github", k, _sanitize_csv_cell(gh.get(k)), ""])

    lc = report.get("leetcode")
    if isinstance(lc, dict):
        for k in (
            "username",
            "ranking",
            "total_solved",
            "easy_solved",
            "medium_solved",
            "hard_solved",
            "acceptance_rate",
            "last_synced_at",
        ):
            writer.writerow(["leetcode", k, _sanitize_csv_cell(lc.get(k)), ""])

    act = report.get("activity")
    if isinstance(act, dict):
        for k, v in act.items():
            writer.writerow(["activity", k, _sanitize_csv_cell(v), ""])

    insights = report.get("insights") or []
    for ins in insights:
        if isinstance(ins, dict):
            writer.writerow(
                [
                    "insight",
                    _sanitize_csv_cell(ins.get("title")),
                    _sanitize_csv_cell(ins.get("sentiment")),
                    _sanitize_csv_cell(ins.get("summary")),
                ]
            )

    cov = report.get("coverage")
    if isinstance(cov, dict):
        for note in cov.get("notes") or []:
            writer.writerow(["coverage", "note", _sanitize_csv_cell(note), ""])

    return buf.getvalue().encode("utf-8")


def render_report_bytes(report: dict[str, Any], fmt: ReportFormat) -> tuple[bytes, str, str]:
    """Serialize a structured report payload to JSON, CSV, or PDF with media type & ext."""
    if fmt == "json":
        return render_report_json(report), "application/json; charset=utf-8", "json"
    if fmt == "csv":
        return render_report_csv(report), "text/csv; charset=utf-8", "csv"
    return build_developer_report_pdf(report), "application/pdf", "pdf"


class ReportService:
    """Assembles session-scoped or public-published developer reports from existing services."""

    def __init__(
        self,
        *,
        profile_service: ProfileService,
        activity_service: ActivityService,
        analytics_service: AnalyticsService,
        intelligence_service: IntelligenceService,
    ) -> None:
        self._profile = profile_service
        self._activity = activity_service
        self._analytics = analytics_service
        self._intelligence = intelligence_service

    async def build_session_report(self, slug: str) -> dict[str, Any]:
        """Build a session-owned developer report (never includes AI conversation history)."""
        profile = await self._profile.get_developer_profile(slug)
        if profile is None:
            raise ProfileNotFoundError(f"Developer profile '{slug}' not found")

        summary = await self._activity.get_activity_summary(profile.slug)
        streaks = await self._activity.get_activity_streaks(profile.slug)
        overview = await self._analytics.get_overview(profile.slug)
        intel = await self._intelligence.get_insights(profile.slug)

        notes: list[str] = list(intel.limitations) if intel is not None else []
        if overview is not None:
            if overview.coverage.github.limitation:
                notes.append(overview.coverage.github.limitation)
            if overview.coverage.leetcode.limitation:
                notes.append(overview.coverage.leetcode.limitation)

        report: dict[str, Any] = {
            "report_version": "1.0",
            "report_scope": "session_private",
            "generated_at": datetime.now(UTC).isoformat(),
            "developer": {
                "slug": profile.slug,
                "display_name": profile.display_name,
                "timezone": profile.timezone,
                "bio": profile.bio,
            },
            "github": (
                profile.github_profile.model_dump(mode="json")
                if profile.github_profile is not None
                else None
            ),
            "leetcode": (
                profile.leetcode_profile.model_dump(mode="json")
                if profile.leetcode_profile is not None
                else None
            ),
            "activity": {
                "github_total": summary.summary.github_total if summary else 0,
                "leetcode_total": summary.summary.leetcode_total if summary else 0,
                "total_activity": summary.summary.total_activity if summary else 0,
                "active_days": summary.summary.active_days if summary else 0,
                "current_streak": streaks.streaks.current_streak if streaks else 0,
                "longest_streak": streaks.streaks.longest_streak if streaks else 0,
                "active_day_ratio": (
                    overview.consistency.active_day_ratio if overview is not None else None
                ),
                "average_per_active_day": summary.summary.average_per_active_day
                if summary
                else 0.0,
            },
            "insights": [
                {
                    "title": item.title,
                    "category": item.category,
                    "sentiment": item.sentiment,
                    "summary": item.description,
                    "data_quality": item.data_quality,
                }
                for item in (intel.insights if intel is not None else [])
            ],
            "coverage": {
                "github": (
                    overview.coverage.github.model_dump(mode="json")
                    if overview is not None
                    else {}
                ),
                "leetcode": (
                    overview.coverage.leetcode.model_dump(mode="json")
                    if overview is not None
                    else {}
                ),
                "notes": list(dict.fromkeys(notes)),
            },
        }
        return report

    @staticmethod
    def build_public_report(public_profile: PublicDeveloperProfileResponse) -> dict[str, Any]:
        """Build a report strictly restricted to published public share sections."""
        return {
            "report_version": "1.0",
            "report_scope": "public_published",
            "generated_at": public_profile.generated_at.isoformat(),
            "developer": {
                "display_name": public_profile.display_name,
                "timezone": public_profile.timezone,
                "bio": public_profile.bio,
            },
            "github": (
                public_profile.github.model_dump(mode="json")
                if public_profile.github is not None
                else None
            ),
            "leetcode": (
                public_profile.leetcode.model_dump(mode="json")
                if public_profile.leetcode is not None
                else None
            ),
            "activity": (
                {
                    "github_total": (
                        public_profile.analytics.github_total if public_profile.analytics else None
                    ),
                    "leetcode_total": (
                        public_profile.analytics.leetcode_total
                        if public_profile.analytics
                        else None
                    ),
                    "total_activity": (
                        public_profile.analytics.total_activity
                        if public_profile.analytics
                        else (
                            public_profile.calendar.total_activity
                            if public_profile.calendar
                            else None
                        )
                    ),
                    "active_days": (
                        public_profile.calendar.active_days
                        if public_profile.calendar
                        else (
                            public_profile.analytics.active_days
                            if public_profile.analytics
                            else None
                        )
                    ),
                    "current_streak": (
                        public_profile.calendar.current_streak if public_profile.calendar else None
                    ),
                    "longest_streak": (
                        public_profile.calendar.longest_streak if public_profile.calendar else None
                    ),
                    "active_day_ratio": (
                        public_profile.analytics.active_day_ratio
                        if public_profile.analytics
                        else None
                    ),
                }
                if (public_profile.calendar is not None or public_profile.analytics is not None)
                else None
            ),
            "insights": [i.model_dump(mode="json") for i in public_profile.insights],
            "coverage": public_profile.coverage.model_dump(mode="json"),
        }
