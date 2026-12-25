import logging
from typing import Any

import httpx

from app.core.config import Settings, get_settings, sanitize_github_token
from app.integrations.base import (
    BaseHTTPClient,
    ProviderAuthenticationError,
    ProviderNotFoundError,
    ProviderResponseError,
    RetryPolicy,
)

logger = logging.getLogger(__name__)


class GitHubClient(BaseHTTPClient):
    """HTTPX client for GitHub REST and GraphQL APIs."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        resolved = settings or get_settings()
        self._token = sanitize_github_token(resolved.github_token)
        self._has_token = bool(self._token)
        self._token_rejected = False
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "Gitlee-Backend/0.1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }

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
        """Return whether a non-placeholder GitHub API token is active."""
        return self._has_token and not self._token_rejected

    def _auth_headers(self) -> dict[str, str] | None:
        if self._token and not self._token_rejected:
            return {"Authorization": f"Bearer {self._token}"}
        return None

    async def _request_public_rest(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        auth_headers = self._auth_headers()
        if auth_headers is None:
            return await self.request_json(method, path, params=params)
        try:
            return await self.request_json(method, path, params=params, headers=auth_headers)
        except ProviderAuthenticationError:
            self._token_rejected = True
            logger.warning(
                "GitHub rejected configured GITHUB_TOKEN (HTTP 401) for public endpoint %s; "
                "retrying without Authorization header.",
                path,
            )
            return await self.request_json(method, path, params=params)

    async def fetch_user(self, username: str) -> dict[str, Any]:
        """Fetch raw GitHub user profile JSON."""
        payload = await self._request_public_rest("GET", f"/users/{username}")
        return dict(payload)

    async def fetch_user_events(
        self, username: str, *, page: int = 1, per_page: int = 30
    ) -> list[dict[str, Any]]:
        """Fetch raw public GitHub activity events for a user."""
        payload = await self._request_public_rest(
            "GET",
            f"/users/{username}/events/public",
            params={"per_page": per_page, "page": page},
        )
        return list(payload)

    async def execute_graphql(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Execute a GitHub GraphQL query against /graphql and validate GraphQL errors."""
        if self._token_rejected:
            raise ProviderAuthenticationError(
                "GitHub rejected the configured GITHUB_TOKEN (HTTP 401) for GraphQL "
                "contribution calendar access. Configure a valid token in backend/.env.production."
            )
        if not self._has_token and self._transport is None:
            raise ProviderAuthenticationError(
                "GitHub GraphQL contribution calendar requires a valid GITHUB_TOKEN. "
                "Public profile and recent events work without a token, but contribution "
                "history requires configuring a personal access token in backend/.env.production."
            )
        try:
            payload = dict(
                await self.request_json(
                    "POST",
                    "/graphql",
                    json_body={"query": query, "variables": variables or {}},
                    headers=self._auth_headers(),
                )
            )
        except ProviderAuthenticationError as exc:
            self._token_rejected = True
            raise ProviderAuthenticationError(
                "GitHub rejected the configured GITHUB_TOKEN (HTTP 401) for GraphQL "
                "contribution calendar access. Configure a valid token in backend/.env.production."
            ) from exc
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
