import logging
from collections.abc import Mapping
from datetime import date
from typing import Any, Self
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ValidationError

from app.config import MCPSettings, get_mcp_settings
from app.schemas.activity import (
    ActivityStreaksOutput,
    ActivitySummaryOutput,
    UnifiedActivityOutput,
)
from app.schemas.common import ProviderName, validate_provider_username, validate_slug
from app.schemas.github import GitHubActivityOutput, GitHubProfileOutput
from app.schemas.health import BackendHealthResponse
from app.schemas.leetcode import (
    LeetCodeProfileOutput,
    LeetCodeStatisticsOutput,
    LeetCodeSubmissionsOutput,
)
from app.schemas.profile import DeveloperProfileOutput

logger = logging.getLogger(__name__)


class BackendClientError(Exception):
    """Base error raised by GitleeBackendClient."""


class BackendConnectionError(BackendClientError):
    """Raised when the FastAPI backend cannot be reached."""


class BackendTimeoutError(BackendConnectionError):
    """Raised when a request to the FastAPI backend times out."""


class BackendResponseError(BackendClientError):
    """Raised when the FastAPI backend returns an unexpected HTTP status or payload."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class BackendNotFoundError(BackendResponseError):
    """Raised when the requested resource does not exist on the FastAPI backend (HTTP 404)."""


class BackendValidationError(BackendResponseError):
    """Raised when the FastAPI backend rejects request parameters (HTTP 400/422)."""


class BackendRateLimitError(BackendResponseError):
    """Raised when the FastAPI backend or upstream provider rate-limits a request (HTTP 429)."""


class BackendUnavailableError(BackendResponseError):
    """Raised when the FastAPI backend or upstream provider is temporarily unavailable."""


class GitleeBackendClient:
    """Async HTTPX client communicating exclusively with the Gitlee FastAPI API."""

    def __init__(
        self,
        settings: MCPSettings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_mcp_settings()
        self._base_url = self._settings.gitlee_api_base_url.rstrip("/")
        self._timeout = self._settings.gitlee_api_timeout_seconds
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    @property
    def base_url(self) -> str:
        """Return the normalized backend base URL."""
        return self._base_url

    @property
    def is_closed(self) -> bool:
        """Return whether the underlying HTTPX client has been closed or not initialized."""
        return self._client is None or self._client.is_closed

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            limits = httpx.Limits(max_connections=20, max_keepalive_connections=10)
            headers = {"Accept": "application/json"}
            token = (self._settings.gitlee_session_token or "").strip()
            if token:
                headers["X-Gitlee-Session"] = token
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=httpx.Timeout(self._timeout),
                limits=limits,
                transport=self._transport,
                headers=headers,
            )
        return self._client

    async def __aenter__(self) -> Self:
        self._get_client()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the shared HTTPX connection pool cleanly."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str | None:
        """Extract a concise, safe error detail message from a backend error response."""
        try:
            body = response.json()
        except ValueError:
            return None

        if isinstance(body, dict):
            detail = body.get("detail")
            if isinstance(detail, str) and detail.strip():
                return detail.strip()[:300]
            if isinstance(detail, list) and detail:
                parts = [
                    str(item.get("msg"))
                    for item in detail
                    if isinstance(item, dict) and item.get("msg")
                ]
                if parts:
                    return "; ".join(parts)[:300]
        return None

    def _map_http_error(self, url: str, response: httpx.Response) -> BackendResponseError:
        code = response.status_code
        detail = self._extract_error_detail(response)
        logger.warning("Gitlee API returned HTTP %s for %s", code, url)

        if code == 404:
            msg = detail or "Requested Gitlee resource was not found."
            return BackendNotFoundError(msg, status_code=code)
        if code in (400, 422):
            msg = detail or f"Gitlee API rejected the request parameters (HTTP {code})."
            return BackendValidationError(msg, status_code=code)
        if code == 429:
            msg = (
                detail
                or "Rate limit exceeded on Gitlee backend or external provider. Please retry later."
            )
            return BackendRateLimitError(msg, status_code=code)
        if code in (502, 503, 504):
            msg = detail or f"Gitlee backend or external provider is unavailable (HTTP {code})."
            return BackendUnavailableError(msg, status_code=code)
        if code >= 500:
            return BackendResponseError(
                f"Internal Gitlee backend error (HTTP {code}).", status_code=code
            )
        return BackendResponseError(
            detail or f"Gitlee API returned HTTP {code}.", status_code=code
        )

    async def _request_model[ModelT: BaseModel](
        self,
        path: str,
        model_cls: type[ModelT],
        *,
        params: Mapping[str, str | int] | None = None,
    ) -> ModelT:
        client = self._get_client()
        try:
            response = await client.get(path, params=params)
        except httpx.TimeoutException as exc:
            logger.warning(
                "Timed out requesting %s%s after %ss",
                self._base_url,
                path,
                self._timeout,
            )
            raise BackendTimeoutError(
                f"Unable to reach Gitlee API (request timed out after {self._timeout}s for {path})"
            ) from exc
        except httpx.RequestError as exc:
            logger.warning("Failed to connect to Gitlee API at %s%s: %s", self._base_url, path, exc)
            raise BackendConnectionError(f"Unable to reach Gitlee API: {exc}") from exc

        if response.status_code >= 400:
            raise self._map_http_error(path, response)

        try:
            payload: Any = response.json()
        except ValueError as exc:
            logger.warning("Invalid JSON payload from Gitlee API %s: %s", path, exc)
            raise BackendResponseError(
                f"Invalid JSON payload returned by Gitlee API for {path}",
                status_code=response.status_code,
            ) from exc

        try:
            return model_cls.model_validate(payload)
        except ValidationError as exc:
            logger.warning("Schema validation failed for %s: %s", path, exc)
            raise BackendResponseError(
                f"Unexpected response schema from Gitlee API for {path}",
                status_code=response.status_code,
            ) from exc

    async def get_health(self) -> BackendHealthResponse:
        """Fetch and validate GET /api/v1/health."""
        return await self._request_model("/api/v1/health", BackendHealthResponse)

    async def get_developer_profile(self, slug: str) -> DeveloperProfileOutput:
        """Fetch GET /api/v1/profiles/{slug}."""
        clean_slug = validate_slug(slug)
        return await self._request_model(
            f"/api/v1/profiles/{quote(clean_slug, safe='')}",
            DeveloperProfileOutput,
        )

    async def lookup_developer(
        self, provider: ProviderName, username: str
    ) -> DeveloperProfileOutput:
        """Fetch GET /api/v1/profiles/lookup/{provider}/{username}."""
        clean_username = validate_provider_username(username, provider)
        return await self._request_model(
            f"/api/v1/profiles/lookup/{quote(provider, safe='')}/{quote(clean_username, safe='')}",
            DeveloperProfileOutput,
        )

    async def get_github_profile(self, username: str) -> GitHubProfileOutput:
        """Fetch GET /api/v1/github/{username}/profile."""
        clean_username = validate_provider_username(username, "github")
        return await self._request_model(
            f"/api/v1/github/{quote(clean_username, safe='')}/profile",
            GitHubProfileOutput,
        )

    async def get_github_activity(self, username: str, limit: int = 30) -> GitHubActivityOutput:
        """Fetch GET /api/v1/github/{username}/activity."""
        clean_username = validate_provider_username(username, "github")
        return await self._request_model(
            f"/api/v1/github/{quote(clean_username, safe='')}/activity",
            GitHubActivityOutput,
            params={"limit": limit},
        )

    async def get_leetcode_profile(self, username: str) -> LeetCodeProfileOutput:
        """Fetch GET /api/v1/leetcode/{username}/profile."""
        clean_username = validate_provider_username(username, "leetcode")
        return await self._request_model(
            f"/api/v1/leetcode/{quote(clean_username, safe='')}/profile",
            LeetCodeProfileOutput,
        )

    async def get_leetcode_submissions(
        self,
        username: str,
        *,
        limit: int = 20,
        offset: int = 0,
        difficulty: str | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> LeetCodeSubmissionsOutput:
        """Fetch GET /api/v1/leetcode/{username}/submissions with optional filters."""
        clean_username = validate_provider_username(username, "leetcode")
        params: dict[str, str | int] = {"limit": limit, "offset": offset}
        if difficulty is not None:
            params["difficulty"] = difficulty
        if status is not None:
            params["status"] = status
        if start_date is not None:
            params["start_date"] = start_date.isoformat()
        if end_date is not None:
            params["end_date"] = end_date.isoformat()
        return await self._request_model(
            f"/api/v1/leetcode/{quote(clean_username, safe='')}/submissions",
            LeetCodeSubmissionsOutput,
            params=params,
        )

    async def get_leetcode_statistics(self, username: str) -> LeetCodeStatisticsOutput:
        """Fetch GET /api/v1/leetcode/{username}/statistics."""
        clean_username = validate_provider_username(username, "leetcode")
        return await self._request_model(
            f"/api/v1/leetcode/{quote(clean_username, safe='')}/statistics",
            LeetCodeStatisticsOutput,
        )

    async def get_activity_calendar(
        self,
        slug: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> UnifiedActivityOutput:
        """Fetch GET /api/v1/activity/{slug}/calendar."""
        clean_slug = validate_slug(slug)
        params: dict[str, str | int] = {}
        if start_date is not None:
            params["start_date"] = start_date.isoformat()
        if end_date is not None:
            params["end_date"] = end_date.isoformat()
        return await self._request_model(
            f"/api/v1/activity/{quote(clean_slug, safe='')}/calendar",
            UnifiedActivityOutput,
            params=params or None,
        )

    async def get_activity_summary(
        self,
        slug: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> ActivitySummaryOutput:
        """Fetch GET /api/v1/activity/{slug}/summary."""
        clean_slug = validate_slug(slug)
        params: dict[str, str | int] = {}
        if start_date is not None:
            params["start_date"] = start_date.isoformat()
        if end_date is not None:
            params["end_date"] = end_date.isoformat()
        return await self._request_model(
            f"/api/v1/activity/{quote(clean_slug, safe='')}/summary",
            ActivitySummaryOutput,
            params=params or None,
        )

    async def get_activity_streaks(self, slug: str) -> ActivityStreaksOutput:
        """Fetch GET /api/v1/activity/{slug}/streaks."""
        clean_slug = validate_slug(slug)
        return await self._request_model(
            f"/api/v1/activity/{quote(clean_slug, safe='')}/streaks",
            ActivityStreaksOutput,
        )
