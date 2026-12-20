from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.integrations.base import (
    BaseHTTPClient,
    ProviderNotFoundError,
    ProviderResponseError,
    RetryPolicy,
)

LEETCODE_PROFILE_QUERY = """
query getUserProfile($username: String!) {
  matchedUser(username: $username) {
    username
    githubUrl
    twitterUrl
    linkedinUrl
    profile {
      realName
      userAvatar
      aboutMe
      countryName
      ranking
    }
    submitStats {
      acSubmissionNum {
        difficulty
        count
        submissions
      }
      totalSubmissionNum {
        difficulty
        count
        submissions
      }
    }
  }
}
"""

LEETCODE_SUBMISSIONS_QUERY = """
query getRecentSubmissions($username: String!, $limit: Int!) {
  recentSubmissionList(username: $username, limit: $limit) {
    id
    title
    titleSlug
    timestamp
    statusDisplay
    lang
  }
}
"""


class LeetCodeClient(BaseHTTPClient):
    """HTTPX client for LeetCode public GraphQL queries."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        resolved = settings or get_settings()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Origin": "https://leetcode.com",
            "Referer": "https://leetcode.com/",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        }
        super().__init__(
            base_url=resolved.leetcode_graphql_url,
            timeout_seconds=resolved.integration_timeout_seconds,
            retry_policy=RetryPolicy(max_retries=resolved.integration_max_retries),
            default_headers=headers,
            transport=transport,
            allow_private_hosts=resolved.gitlee_allow_private_provider_hosts,
            provider_name="leetcode",
        )

    async def execute_query(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Execute a GraphQL query against LeetCode and validate GraphQL-level errors."""
        raw = await self.request_json(
            "POST",
            "",
            json_body={"query": query, "variables": variables or {}},
        )
        if not isinstance(raw, dict):
            raise ProviderResponseError("Unexpected non-object GraphQL payload from LeetCode")

        errors = raw.get("errors")
        if errors:
            messages = [
                err.get("message", str(err)) if isinstance(err, dict) else str(err)
                for err in errors
            ]
            combined = "; ".join(messages)
            if "does not exist" in combined.lower() or "not found" in combined.lower():
                raise ProviderNotFoundError(combined)
            raise ProviderResponseError(f"LeetCode GraphQL error: {combined}")

        if "data" not in raw or not isinstance(raw["data"], dict):
            raise ProviderResponseError("LeetCode GraphQL response missing 'data' object")

        return raw

    async def get_user_profile(self, username: str) -> dict[str, Any]:
        """Fetch raw matchedUser profile and submission stats payload."""
        return await self.execute_query(
            LEETCODE_PROFILE_QUERY,
            variables={"username": username},
        )

    async def get_submission_history(
        self, username: str, limit: int = 20
    ) -> dict[str, Any]:
        """Fetch recentSubmissionList payload (bounded by LeetCode public GraphQL rules)."""
        bounded_limit = min(max(limit, 1), 50)
        return await self.execute_query(
            LEETCODE_SUBMISSIONS_QUERY,
            variables={"username": username, "limit": bounded_limit},
        )

    async def get_user_statistics(self, username: str) -> dict[str, Any]:
        """Fetch raw matchedUser statistics payload."""
        return await self.get_user_profile(username)
