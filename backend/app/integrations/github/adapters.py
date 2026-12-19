from datetime import date, datetime, timedelta
from typing import Any, Protocol

from app.integrations.base import ProviderNotFoundError, ProviderResponseError
from app.integrations.github.client import GitHubClient
from app.schemas.common import (
    GitHubActivityRecord,
    GitHubCommitSummary,
    GitHubEventRecord,
    GitHubProfileData,
    NormalizedDeveloperProfile,
)

CONTRIBUTION_CALENDAR_QUERY = """
query($username: String!, $from: DateTime, $to: DateTime) {
  user(login: $username) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


class GitHubProfileAdapterProtocol(Protocol):
    """Contract for fetching normalized GitHub developer profiles."""

    async def get_profile(self, username: str) -> NormalizedDeveloperProfile: ...

    async def get_profile_details(self, username: str) -> GitHubProfileData: ...


class GitHubContributionAdapterProtocol(Protocol):
    """Contract for fetching normalized GitHub daily contributions."""

    async def get_contributions(
        self,
        username: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[GitHubActivityRecord]: ...


class GitHubActivityAdapterProtocol(Protocol):
    """Contract for fetching normalized GitHub event activity records."""

    async def get_recent_activity(self, username: str) -> list[GitHubActivityRecord]: ...

    async def get_recent_events(
        self, username: str, limit: int = 30
    ) -> list[GitHubEventRecord]: ...


class GitHubProfileAdapter:
    """Adapter translating GitHub REST user responses into profile schemas."""

    def __init__(self, client: GitHubClient) -> None:
        self._client = client

    @staticmethod
    def parse_profile_data(raw: dict[str, Any]) -> GitHubProfileData:
        """Normalize a raw GitHub user JSON payload into full GitHubProfileData."""
        login = raw.get("login")
        html_url = raw.get("html_url")
        if not login or not html_url:
            raise ProviderResponseError(
                "GitHub user payload missing required 'login' or 'html_url'"
            )
        raw_id = raw.get("id")
        return GitHubProfileData(
            username=str(login),
            provider_user_id=str(raw_id) if raw_id is not None else None,
            display_name=raw.get("name") or str(login),
            avatar_url=raw.get("avatar_url"),
            bio=raw.get("bio"),
            public_repos=int(raw.get("public_repos") or 0),
            followers=int(raw.get("followers") or 0),
            following=int(raw.get("following") or 0),
            profile_url=str(html_url),
        )

    @classmethod
    def parse_profile(cls, raw: dict[str, Any]) -> NormalizedDeveloperProfile:
        """Normalize a raw GitHub user JSON payload into NormalizedDeveloperProfile."""
        data = cls.parse_profile_data(raw)
        return NormalizedDeveloperProfile(
            username=data.username,
            display_name=data.display_name,
            avatar_url=data.avatar_url,
            profile_url=data.profile_url,
            platform="github",
        )

    async def get_profile(self, username: str) -> NormalizedDeveloperProfile:
        """Fetch and normalize a GitHub developer profile."""
        raw = await self._client.fetch_user(username)
        return self.parse_profile(raw)

    async def get_profile_details(self, username: str) -> GitHubProfileData:
        """Fetch and normalize full GitHub profile details."""
        raw = await self._client.fetch_user(username)
        return self.parse_profile_data(raw)


class GitHubContributionAdapter:
    """Adapter translating GitHub GraphQL contribution calendars into GitHubActivityRecord."""

    MAX_WINDOW_DAYS = 365

    def __init__(self, client: GitHubClient) -> None:
        self._client = client

    @staticmethod
    def parse_contribution_calendar(raw: dict[str, Any]) -> list[GitHubActivityRecord]:
        """Normalize a GitHub GraphQL contributionsCollection response."""
        user_data = (raw.get("data") or {}).get("user")
        if user_data is None:
            raise ProviderNotFoundError("GitHub user not found in GraphQL response")
        try:
            weeks = user_data["contributionsCollection"]["contributionCalendar"]["weeks"]
        except (KeyError, TypeError) as exc:
            raise ProviderResponseError("Malformed GitHub contribution calendar payload") from exc

        records: list[GitHubActivityRecord] = []
        for week in weeks:
            for day in week.get("contributionDays", []):
                records.append(
                    GitHubActivityRecord(
                        date=date.fromisoformat(day["date"]),
                        contribution_count=int(day.get("contributionCount", 0)),
                        contribution_type="total",
                    )
                )
        return records

    @classmethod
    def _build_date_windows(
        cls, start_date: date | None, end_date: date | None
    ) -> list[tuple[date | None, date | None]]:
        if start_date is None and end_date is None:
            return [(None, None)]
        if start_date is not None and end_date is not None and start_date > end_date:
            raise ValueError("start_date must be on or before end_date")
        if start_date is None or end_date is None:
            return [(start_date, end_date)]

        windows: list[tuple[date | None, date | None]] = []
        cursor = start_date
        while cursor <= end_date:
            window_end = min(cursor + timedelta(days=cls.MAX_WINDOW_DAYS - 1), end_date)
            windows.append((cursor, window_end))
            cursor = window_end + timedelta(days=1)
        return windows

    async def get_contributions(
        self,
        username: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[GitHubActivityRecord]:
        """Fetch and normalize daily GitHub contributions, chunking ranges > 365 days."""
        merged: dict[date, GitHubActivityRecord] = {}
        for win_start, win_end in self._build_date_windows(start_date, end_date):
            variables: dict[str, Any] = {"username": username}
            if win_start is not None:
                variables["from"] = f"{win_start.isoformat()}T00:00:00Z"
            if win_end is not None:
                variables["to"] = f"{win_end.isoformat()}T23:59:59Z"
            raw = await self._client.execute_graphql(
                CONTRIBUTION_CALENDAR_QUERY, variables=variables
            )
            for item in self.parse_contribution_calendar(raw):
                merged[item.date] = item

        return [merged[d] for d in sorted(merged)]


class GitHubActivityAdapter:
    """Adapter translating GitHub public repository events into activity and event schemas."""

    def __init__(self, client: GitHubClient) -> None:
        self._client = client

    @staticmethod
    def parse_events(events: list[dict[str, Any]]) -> list[GitHubActivityRecord]:
        """Aggregate raw GitHub event objects by UTC date and event type."""
        grouped: dict[tuple[date, str], int] = {}
        for event in events:
            created_at = event.get("created_at")
            event_type = str(event.get("type") or "event")
            if not created_at:
                continue
            dt = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
            key = (dt.date(), event_type)
            grouped[key] = grouped.get(key, 0) + 1

        return [
            GitHubActivityRecord(
                date=activity_date,
                contribution_count=count,
                contribution_type=event_type,
            )
            for (activity_date, event_type), count in sorted(grouped.items())
        ]

    @staticmethod
    def parse_event_records(events: list[dict[str, Any]]) -> list[GitHubEventRecord]:
        """Normalize raw GitHub public events preserving repo name, timestamp, and commits."""
        records: list[GitHubEventRecord] = []
        for event in events:
            event_id = event.get("id")
            created_at = event.get("created_at")
            if not event_id or not created_at:
                continue

            repo_info = event.get("repo") or {}
            repo_name = str(repo_info.get("name") or "unknown/unknown")
            event_type = str(event.get("type") or "Event")
            payload = event.get("payload") or {}
            raw_ref = payload.get("ref")
            branch = (
                str(raw_ref).removeprefix("refs/heads/")
                if raw_ref
                else None
            )

            raw_commits = payload.get("commits") or []
            commits = [
                GitHubCommitSummary(
                    sha=str(commit["sha"]),
                    message=str(commit.get("message") or ""),
                    url=commit.get("url"),
                    author_name=(commit.get("author") or {}).get("name"),
                )
                for commit in raw_commits
                if isinstance(commit, dict) and commit.get("sha")
            ]
            commit_count = int(payload.get("size") or len(commits))
            occurred_at = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))

            records.append(
                GitHubEventRecord(
                    event_id=str(event_id),
                    event_type=event_type,
                    repo_name=repo_name,
                    occurred_at=occurred_at,
                    branch=branch,
                    commit_count=commit_count,
                    commits=commits,
                )
            )
        return records

    async def get_recent_activity(self, username: str) -> list[GitHubActivityRecord]:
        """Fetch and normalize recent public GitHub activity event counts."""
        raw_events = await self._client.fetch_user_events(username)
        return self.parse_events(raw_events)

    async def get_recent_events(
        self, username: str, limit: int = 30
    ) -> list[GitHubEventRecord]:
        """Fetch and normalize recent GitHub public events with repository and commit metadata."""
        per_page = min(max(limit, 1), 100)
        raw_events = await self._client.fetch_user_events(username, per_page=per_page)
        return self.parse_event_records(raw_events)[:limit]
