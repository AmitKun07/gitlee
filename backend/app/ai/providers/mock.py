import json
import re
from typing import Any

from app.ai.schemas import AIChatMessage, AIModelMetadata, AIProviderHealth, AITokenUsage

_CONTEXT_MARKER_RE = re.compile(
    r"<gitlee_developer_context_json>\s*(\{.*?\})\s*</gitlee_developer_context_json>",
    re.DOTALL,
)


class MockAIProvider:
    """Deterministic grounded AI provider for offline verification and tests.

    Never fabricates numbers: every fact and limitation is derived directly from
    the sanitized GroundedDeveloperContext embedded in the prompt.
    """

    def __init__(self, *, model: str = "gitlee-deterministic-v1", enabled: bool = True) -> None:
        self._model = model
        self._enabled = enabled

    @property
    def name(self) -> str:
        return "mock"

    @property
    def model(self) -> str:
        return self._model

    @staticmethod
    def _extract_context(messages: list[AIChatMessage]) -> dict[str, Any]:
        for msg in messages:
            match = _CONTEXT_MARKER_RE.search(msg.content)
            if match:
                try:
                    parsed = json.loads(match.group(1))
                    if isinstance(parsed, dict):
                        return parsed
                except ValueError:
                    pass
        return {}

    async def generate_structured(
        self,
        messages: list[AIChatMessage],
        *,
        max_tokens: int | None = None,
    ) -> tuple[dict[str, Any], AIModelMetadata]:
        """Produce a grounded JSON response reflecting actual context metrics."""
        _ = max_tokens
        ctx = self._extract_context(messages)
        question = ""
        for msg in reversed(messages):
            if msg.role == "user":
                question = msg.content.lower()
                break

        dev = ctx.get("developer", {}) if isinstance(ctx.get("developer"), dict) else {}
        period = ctx.get("period", {}) if isinstance(ctx.get("period"), dict) else {}
        activity = (
            ctx.get("activity_summary", {}) if isinstance(ctx.get("activity_summary"), dict) else {}
        )
        consistency = (
            ctx.get("consistency", {}) if isinstance(ctx.get("consistency"), dict) else {}
        )
        github = ctx.get("github", {}) if isinstance(ctx.get("github"), dict) else {}
        leetcode = ctx.get("leetcode", {}) if isinstance(ctx.get("leetcode"), dict) else {}
        trends = ctx.get("trend_comparisons", [])
        insights = ctx.get("insights", [])
        limitations = [str(x) for x in ctx.get("limitations", [])]

        from_d = period.get("from_date", "N/A")
        to_d = period.get("to_date", "N/A")
        slug = dev.get("slug", "developer")

        observed_facts: list[str] = []
        interpretations: list[str] = []
        recommendations: list[str] = []
        unavailable: list[str] = list(limitations[:4])
        cited_metrics: list[str] = []
        cited_insight_ids: list[str] = [
            str(item["id"])
            for item in insights[:4]
            if isinstance(item, dict) and item.get("id")
        ]

        total_act = activity.get("total_recorded_contributions")
        active_days = activity.get("active_days")
        obs_days = consistency.get("observed_coverage_days", 0)
        ratio = consistency.get("active_day_ratio")
        cur_streak = consistency.get("current_streak")

        if obs_days and active_days is not None:
            pct = f"{round(float(ratio) * 100.0, 1)}%" if ratio is not None else "unavailable"
            observed_facts.append(
                f"Between {from_d} and {to_d}, {slug} recorded {total_act} total activities "
                f"across {active_days} active days ({obs_days} observed coverage days, "
                f"active ratio {pct})."
            )
            cited_metrics.extend(
                ["total_recorded_contributions", "active_days", "active_day_ratio"]
            )

        if github.get("connected") is False:
            unavailable.append("GitHub account is not connected to this Gitlee profile.")
        elif github.get("contributions_available"):
            observed_facts.append(
                f"GitHub GraphQL calendar recorded {github.get('total_contributions')} "
                f"contributions across {github.get('active_contribution_days')} active days."
            )
            cited_metrics.append("github_contributions")
        else:
            unavailable.append(
                "GitHub contribution calendar history is unavailable in the persisted dataset."
            )

        if leetcode.get("connected") is False:
            unavailable.append("LeetCode account is not connected to this Gitlee profile.")
        elif leetcode.get("total_solved") is not None:
            observed_facts.append(
                f"LeetCode cumulative solved total: {leetcode.get('total_solved')} "
                f"(Easy {leetcode.get('easy_solved')}, Medium {leetcode.get('medium_solved')}, "
                f"Hard {leetcode.get('hard_solved')}); "
                f"{leetcode.get('recorded_submissions_in_range', 0)} "
                "recorded submissions in window."
            )
            cited_metrics.append("leetcode_total_solved")

        if "plan" in question or "improve" in question or "consisten" in question:
            if obs_days == 0:
                answer = (
                    f"Synchronized activity coverage for {slug} ({from_d} to {to_d}) is currently "
                    "empty, so I cannot build a baseline consistency metric without syncing GitHub "
                    "or LeetCode first."
                )
                recommendations.append(
                    "Link and sync your GitHub or LeetCode account to build an observed baseline."
                )
            else:
                answer = (
                    f"Over {from_d} to {to_d}, {slug} logged {active_days} active days out of "
                    f"{obs_days} covered days (current streak: {cur_streak} days). Focus your next "
                    "30 days on steady multi-day cadence using your observed baseline."
                )
                recommendations.append(
                    "Schedule 3-4 repeatable weekly coding or problem-solving checkpoints "
                    "to build consistency."
                )
                if leetcode.get("connected") and (leetcode.get("medium_solved") or 0) < (
                    leetcode.get("easy_solved") or 0
                ):
                    recommendations.append(
                        "Mix 1-2 Medium LeetCode problems weekly alongside repository commits."
                    )
        elif "leetcode" in question or "difficulty" in question:
            if not leetcode.get("connected"):
                answer = (
                    f"LeetCode is not linked for {slug}, so problem-solving progress and "
                    "difficulty metrics are currently unavailable."
                )
            else:
                answer = (
                    f"Cumulative LeetCode stats show {leetcode.get('total_solved')} solved "
                    f"(Easy {leetcode.get('easy_solved')}, Medium {leetcode.get('medium_solved')}, "
                    f"Hard {leetcode.get('hard_solved')}) with "
                    f"{leetcode.get('recorded_submissions_in_range', 0)} recent submissions "
                    f"persisted between {from_d} and {to_d}."
                )
                interpretations.append(
                    "Submission counts reflect LeetCode's bounded recentSubmissionList window."
                )
        elif "github" in question:
            if not github.get("connected"):
                answer = f"GitHub is not linked for {slug}."
            elif github.get("contributions_available"):
                answer = (
                    f"GitHub recorded {github.get('total_contributions')} contributions across "
                    f"{github.get('active_contribution_days')} active days ({from_d} to {to_d}), "
                    f"alongside {github.get('recent_events_count', 0)} recent public events."
                )
            else:
                answer = (
                    f"GitHub is connected for {slug} ({github.get('recent_events_count', 0)} "
                    "recent public events), but daily contribution calendar counts are unavailable."
                )
        elif "trend" in question or "compar" in question:
            comp_trends = [
                t for t in trends if isinstance(t, dict) and t.get("comparable") is True
            ]
            if comp_trends:
                t0 = comp_trends[0]
                answer = (
                    f"Comparing {from_d}..{to_d} against the prior covered window: "
                    f"{t0.get('label')} moved from {t0.get('previous_value')} to "
                    f"{t0.get('current_value')} ({t0.get('direction')})."
                )
            else:
                answer = (
                    f"Prior-window coverage before {from_d} is insufficient for a statistically "
                    "fair period-over-period comparison."
                )
                unavailable.append(
                    "Previous equal-length window lacks synchronized provider coverage."
                )
        else:
            if obs_days == 0:
                answer = (
                    f"No synchronized provider coverage intersects {from_d} to {to_d} for {slug}."
                )
            else:
                answer = (
                    f"Summary for {slug} ({from_d} to {to_d}): {total_act} recorded activities "
                    f"across {active_days} active days, with a {cur_streak}-day active streak."
                )

        if insights and isinstance(insights[0], dict):
            interpretations.append(str(insights[0].get("description", "")))

        if not recommendations and obs_days > 0:
            recommendations.append(
                "Review weekly consistency and check back after the next provider sync."
            )

        # Deduplicate cleanly while preserving order
        dedup_unavailable = list(dict.fromkeys(x for x in unavailable if x))
        dedup_facts = list(dict.fromkeys(x for x in observed_facts if x))
        dedup_interp = list(dict.fromkeys(x for x in interpretations if x))
        dedup_recs = list(dict.fromkeys(x for x in recommendations if x))

        payload = {
            "answer": answer,
            "observed_facts": dedup_facts,
            "interpretations": dedup_interp,
            "recommendations": dedup_recs,
            "unavailable_information": dedup_unavailable,
            "cited_metrics": list(dict.fromkeys(cited_metrics)),
            "cited_insight_ids": list(dict.fromkeys(cited_insight_ids)),
        }
        return payload, AIModelMetadata(
            provider=self.name,
            model=self._model,
            usage=AITokenUsage(prompt_tokens=0, completion_tokens=0, total_tokens=0),
            latency_ms=1,
        )

    async def check_availability(self) -> AIProviderHealth:
        return AIProviderHealth(
            enabled=self._enabled,
            provider=self.name,
            model=self._model,
            available=self._enabled,
            detail=(
                "Deterministic mock AI provider ready."
                if self._enabled
                else "AI Coach is disabled in backend configuration."
            ),
        )

    async def aclose(self) -> None:
        return None
