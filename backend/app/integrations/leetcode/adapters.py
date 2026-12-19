from datetime import UTC, datetime
from typing import Any, Protocol

from app.integrations.base import ProviderNotFoundError, ProviderResponseError
from app.integrations.leetcode.client import LeetCodeClient
from app.schemas.common import (
    LeetCodeProfileData,
    LeetCodeStatsRecord,
    LeetCodeSubmissionRecord,
    NormalizedDeveloperProfile,
)


class LeetCodeProfileAdapterProtocol(Protocol):
    """Contract for fetching normalized LeetCode developer profiles."""

    async def get_profile(self, username: str) -> NormalizedDeveloperProfile: ...

    async def get_profile_details(self, username: str) -> LeetCodeProfileData: ...


class LeetCodeSubmissionAdapterProtocol(Protocol):
    """Contract for fetching normalized LeetCode submission records."""

    async def get_submissions(
        self, username: str, limit: int = 20
    ) -> list[LeetCodeSubmissionRecord]: ...


class LeetCodeStatisticsAdapterProtocol(Protocol):
    """Contract for fetching normalized LeetCode statistics."""

    async def get_statistics(self, username: str) -> LeetCodeStatsRecord: ...


def normalize_difficulty(raw_difficulty: Any) -> str:
    """Normalize difficulty labels safely without guessing missing values."""
    if not raw_difficulty:
        return "unknown"
    text = str(raw_difficulty).strip().lower()
    if text in {"easy", "medium", "hard"}:
        return text.capitalize()
    return str(raw_difficulty).strip()


def _parse_submission_timestamp(raw_ts: Any) -> datetime:
    if isinstance(raw_ts, (int, float)):
        return datetime.fromtimestamp(int(raw_ts), tz=UTC)
    text = str(raw_ts).strip()
    if text.isdigit():
        return datetime.fromtimestamp(int(text), tz=UTC)
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


class LeetCodeProfileAdapter:
    """Adapter translating LeetCode matchedUser GraphQL payloads into profile schemas."""

    def __init__(self, client: LeetCodeClient) -> None:
        self._client = client

    @staticmethod
    def parse_profile_data(raw: dict[str, Any]) -> LeetCodeProfileData:
        """Normalize a LeetCode matchedUser payload into full LeetCodeProfileData."""
        data = raw.get("data")
        if not isinstance(data, dict):
            raise ProviderResponseError("LeetCode response missing 'data' object")

        matched_user = data.get("matchedUser")
        if matched_user is None:
            raise ProviderNotFoundError("LeetCode user not found")

        username = matched_user.get("username")
        if not username:
            raise ProviderResponseError("LeetCode user payload missing 'username'")

        profile = matched_user.get("profile") or {}
        ranking_raw = profile.get("ranking")
        ranking = int(ranking_raw) if isinstance(ranking_raw, int) and ranking_raw >= 0 else None

        return LeetCodeProfileData(
            username=str(username),
            display_name=profile.get("realName") or str(username),
            avatar_url=profile.get("userAvatar"),
            bio=profile.get("aboutMe") or None,
            country=profile.get("countryName") or None,
            github_url=matched_user.get("githubUrl") or None,
            ranking=ranking,
            profile_url=f"https://leetcode.com/u/{username}/",
        )

    @classmethod
    def parse_profile(cls, raw: dict[str, Any]) -> NormalizedDeveloperProfile:
        """Normalize a LeetCode matchedUser payload into NormalizedDeveloperProfile."""
        data = cls.parse_profile_data(raw)
        return NormalizedDeveloperProfile(
            username=data.username,
            display_name=data.display_name,
            avatar_url=data.avatar_url,
            profile_url=data.profile_url,
            platform="leetcode",
        )

    async def get_profile(self, username: str) -> NormalizedDeveloperProfile:
        """Fetch and normalize a LeetCode developer profile."""
        raw = await self._client.get_user_profile(username)
        return self.parse_profile(raw)

    async def get_profile_details(self, username: str) -> LeetCodeProfileData:
        """Fetch and normalize full LeetCode profile details."""
        raw = await self._client.get_user_profile(username)
        return self.parse_profile_data(raw)


class LeetCodeSubmissionAdapter:
    """Adapter translating LeetCode submission responses into LeetCodeSubmissionRecord."""

    def __init__(self, client: LeetCodeClient) -> None:
        self._client = client

    @staticmethod
    def parse_submissions(raw: dict[str, Any]) -> list[LeetCodeSubmissionRecord]:
        """Normalize LeetCode recentSubmissionList response objects."""
        data = raw.get("data")
        if not isinstance(data, dict) or "recentSubmissionList" not in data:
            raise ProviderResponseError("Malformed LeetCode recentSubmissionList payload")

        items = data.get("recentSubmissionList")
        if items is None:
            return []
        if not isinstance(items, list):
            raise ProviderResponseError("LeetCode recentSubmissionList must be a list")

        submissions: list[LeetCodeSubmissionRecord] = []
        for item in items:
            if not isinstance(item, dict):
                raise ProviderResponseError("Invalid submission item in LeetCode response")
            raw_ts = item.get("timestamp")
            title = item.get("title")
            if raw_ts is None or not title:
                continue
            try:
                submitted_at = _parse_submission_timestamp(raw_ts)
            except (ValueError, OverflowError) as exc:
                raise ProviderResponseError(f"Invalid LeetCode timestamp '{raw_ts}'") from exc

            submission_id = item.get("id")
            status_val = item.get("statusDisplay") or item.get("status") or "unknown"
            submissions.append(
                LeetCodeSubmissionRecord(
                    submission_id=str(submission_id) if submission_id is not None else None,
                    problem_title=str(title),
                    problem_slug=item.get("titleSlug"),
                    difficulty=normalize_difficulty(item.get("difficulty")),
                    status=str(status_val),
                    language=item.get("lang"),
                    submitted_at=submitted_at,
                )
            )
        return submissions

    async def get_submissions(
        self, username: str, limit: int = 20
    ) -> list[LeetCodeSubmissionRecord]:
        """Fetch and normalize recent LeetCode submissions."""
        raw = await self._client.get_submission_history(username, limit=limit)
        return self.parse_submissions(raw)


class LeetCodeStatisticsAdapter:
    """Adapter translating LeetCode problem-solving stats into LeetCodeStatsRecord."""

    def __init__(self, client: LeetCodeClient) -> None:
        self._client = client

    @staticmethod
    def parse_statistics(raw: dict[str, Any]) -> LeetCodeStatsRecord:
        """Normalize LeetCode difficulty breakdown and submission acceptance statistics."""
        data = raw.get("data")
        if not isinstance(data, dict):
            raise ProviderResponseError("LeetCode response missing 'data' object")

        matched_user = data.get("matchedUser")
        if matched_user is None:
            raise ProviderNotFoundError("LeetCode user not found")

        username = matched_user.get("username")
        if not username:
            raise ProviderResponseError("LeetCode user payload missing 'username'")

        profile = matched_user.get("profile") or {}
        submit_stats = matched_user.get("submitStats") or {}
        ac_nums = submit_stats.get("acSubmissionNum") or []
        total_nums = submit_stats.get("totalSubmissionNum") or []

        ac_counts: dict[str, int] = {}
        ac_submissions: dict[str, int] = {}
        for entry in ac_nums:
            if not isinstance(entry, dict):
                continue
            diff = str(entry.get("difficulty", "")).lower()
            ac_counts[diff] = int(entry.get("count") or 0)
            if entry.get("submissions") is not None:
                ac_submissions[diff] = int(entry["submissions"])

        total_submissions_map: dict[str, int] = {}
        for entry in total_nums:
            if not isinstance(entry, dict):
                continue
            diff = str(entry.get("difficulty", "")).lower()
            if entry.get("submissions") is not None:
                total_submissions_map[diff] = int(entry["submissions"])

        accepted_all = ac_submissions.get("all")
        total_all = total_submissions_map.get("all")
        acceptance_rate: float | None = None
        if accepted_all is not None and total_all is not None and total_all > 0:
            acceptance_rate = round((accepted_all / total_all) * 100.0, 2)

        ranking_raw = profile.get("ranking")
        ranking = int(ranking_raw) if isinstance(ranking_raw, int) and ranking_raw >= 0 else None

        return LeetCodeStatsRecord(
            username=str(username),
            ranking=ranking,
            total_solved=ac_counts.get("all", 0),
            easy_solved=ac_counts.get("easy", 0),
            medium_solved=ac_counts.get("medium", 0),
            hard_solved=ac_counts.get("hard", 0),
            accepted_submissions=accepted_all,
            total_submissions=total_all,
            acceptance_rate=acceptance_rate,
        )

    async def get_statistics(self, username: str) -> LeetCodeStatsRecord:
        """Fetch and normalize LeetCode difficulty statistics."""
        raw = await self._client.get_user_statistics(username)
        return self.parse_statistics(raw)
