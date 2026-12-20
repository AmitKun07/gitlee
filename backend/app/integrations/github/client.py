from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.integrations.base import (
    BaseHTTPClient,
    ProviderAuthenticationError,
    ProviderNotFoundError,
    ProviderResponseError,
    RetryPolicy,
)


class GitHubClient(BaseHTTPClient):
    """HTTPX client for GitHub REST and GraphQL APIs."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        resolved = settings or get_settings()
        self._has_token = bool(resolved.github_token)
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "Gitlee-Backend/0.1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if resolved.github_token:
            headers["Authorization"] = f"Bearer {resolved.github_token}"

        super().__init__(
            base_url=resolved.github_api_base_url,
            timeout_seconds=resolved.integration_timeout_seconds,
            retry_policy=RetryPolicy(max_retries=resolved.integration_max_retries),
            default_headers=headers,
            transport=transport,
            allow_private_hosts=resolved.gitlee_allow_private_provider_hosts,
            provider_name="github",
        )

    @property
    def has_token(self) -> bool:
        """Return whether a GitHub API token is configured."""
        return self._has_token

    async def fetch_user(self, username: str) -> dict[str, Any]:
        """Fetch raw GitHub user profile JSON."""
        payload = await self.request_json("GET", f"/users/{username}")
        return dict(payload)

    async def fetch_user_events(
        self, username: str, *, page: int = 1, per_page: int = 30
    ) -> list[dict[str, Any]]:
        """Fetch raw public GitHub activity events for a user."""
        payload = await self.request_json(
            "GET",
            f"/users/{username}/events/public",
            params={"per_page": per_page, "page": page},
        )
        return list(payload)

    async def execute_graphql(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Execute a GitHub GraphQL query against /graphql and validate GraphQL errors."""
        if not self._has_token and self._transport is None:
            raise ProviderAuthenticationError(
                "Authentication required: GitHub GraphQL contributions require GITHUB_TOKEN"
            )
        payload = dict(
            await self.request_json(
                "POST",
                "/graphql",
                json_body={"query": query, "variables": variables or {}},
            )
        )
        errors = payload.get("errors")
        if errors:
            for err in errors:
                if isinstance(err, dict) and err.get("type") == "NOT_FOUND":
                    raise ProviderNotFoundError(err.get("message") or "GitHub user not found")
            first_msg = (
                errors[0].get("message")
                if isinstance(errors[0], dict)
                else str(errors[0])
            )
            raise ProviderResponseError(f"GitHub GraphQL error: {first_msg}")
        return payload
