import asyncio
import logging
import random
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel

from app.core.correlation import get_request_id
from app.core.metrics import metrics_registry
from app.core.url_safety import validate_safe_external_url

logger = logging.getLogger(__name__)


class IntegrationError(Exception):
    """Base error raised by external provider clients and adapters."""


class ProviderConnectionError(IntegrationError):
    """Raised when an external provider cannot be reached or times out."""


class ProviderAuthenticationError(IntegrationError):
    """Raised when provider authentication fails or credentials are missing."""


class ProviderNotFoundError(IntegrationError):
    """Raised when a requested resource or user does not exist on the provider."""


class ProviderRateLimitError(IntegrationError):
    """Raised when an external provider rejects a request due to rate limiting."""

    def __init__(self, message: str, reset_at: datetime | None = None) -> None:
        super().__init__(message)
        self.reset_at = reset_at


class ProviderResponseError(IntegrationError):
    """Raised when an external provider returns an unexpected response or payload."""


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Retry policy configuration for transient HTTP failures."""

    max_retries: int = 2
    backoff_seconds: float = 0.5
    jitter_seconds: float = 0.25
    retry_statuses: tuple[int, ...] = (429, 500, 502, 503, 504)


class RateLimitInfo(BaseModel):
    """Parsed HTTP rate-limit metadata from provider response headers."""

    limit: int | None = None
    remaining: int | None = None
    reset_at: datetime | None = None


def parse_rate_limit_headers(headers: httpx.Headers) -> RateLimitInfo:
    """Extract standard rate-limit headers into a RateLimitInfo model."""
    limit_raw = headers.get("x-ratelimit-limit")
    remaining_raw = headers.get("x-ratelimit-remaining")
    reset_raw = headers.get("x-ratelimit-reset")

    limit = int(limit_raw) if limit_raw and limit_raw.isdigit() else None
    remaining = int(remaining_raw) if remaining_raw and remaining_raw.isdigit() else None
    reset_at: datetime | None = None
    if reset_raw and reset_raw.isdigit():
        reset_at = datetime.fromtimestamp(int(reset_raw), tz=UTC)

    return RateLimitInfo(limit=limit, remaining=remaining, reset_at=reset_at)


class BaseHTTPClient:
    """Reusable async HTTPX client with pooling, timeouts, retries, and rate-limit awareness."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 10.0,
        retry_policy: RetryPolicy | None = None,
        default_headers: dict[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        max_connections: int = 20,
        max_keepalive_connections: int = 10,
        allow_private_hosts: bool = False,
        provider_name: str = "external",
    ) -> None:
        cleaned_base = base_url.rstrip("/")
        if transport is None:
            cleaned_base = validate_safe_external_url(
                cleaned_base,
                allow_private_hosts=allow_private_hosts,
                allow_http=True,
                resolve_dns=True,
            ).rstrip("/")
        else:
            cleaned_base = validate_safe_external_url(
                cleaned_base,
                allow_private_hosts=True,
                allow_http=True,
                resolve_dns=False,
            ).rstrip("/")

        self._base_url = cleaned_base
        self._timeout = httpx.Timeout(timeout_seconds, connect=min(timeout_seconds, 5.0))
        self._limits = httpx.Limits(
            max_connections=max_connections,
            max_keepalive_connections=max_keepalive_connections,
        )
        self._retry_policy = retry_policy or RetryPolicy()
        self._default_headers = default_headers or {}
        self._transport = transport
        self._provider_name = provider_name
        self._client: httpx.AsyncClient | None = None
        self.last_rate_limit: RateLimitInfo | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
                limits=self._limits,
                headers=self._default_headers,
                transport=self._transport,
                follow_redirects=False,
            )
        return self._client

    async def aclose(self) -> None:
        """Close the underlying pooled HTTPX AsyncClient."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Execute an HTTP request with retry and rate-limit handling, returning decoded JSON."""
        client = self._get_client()
        attempts = self._retry_policy.max_retries + 1
        started = time.perf_counter()

        req_headers = dict(headers) if headers else {}
        req_id = get_request_id()
        if req_id and "X-Request-ID" not in req_headers:
            req_headers["X-Request-ID"] = req_id

        for attempt in range(attempts):
            try:
                response = await client.request(
                    method=method,
                    url=path,
                    params=params,
                    json=json_body,
                    headers=req_headers or None,
                )
            except httpx.RequestError as exc:
                if attempt < attempts - 1:
                    jitter = random.uniform(0.0, self._retry_policy.jitter_seconds)
                    await asyncio.sleep(self._retry_policy.backoff_seconds * (2**attempt) + jitter)
                    continue
                outcome = "timeout" if isinstance(exc, httpx.TimeoutException) else "error"
                metrics_registry.record_provider_request(
                    provider=self._provider_name,
                    outcome=outcome,
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )
                raise ProviderConnectionError(
                    f"Connection failure for {path}: {type(exc).__name__}"
                ) from exc

            self.last_rate_limit = parse_rate_limit_headers(response.headers)

            if response.status_code == 401:
                metrics_registry.record_provider_request(
                    provider=self._provider_name,
                    outcome="error",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )
                raise ProviderAuthenticationError(
                    f"Authentication required or invalid credentials for {path}"
                )

            if response.status_code == 404:
                metrics_registry.record_provider_request(
                    provider=self._provider_name,
                    outcome="not_found",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )
                raise ProviderNotFoundError(f"Resource not found at {path}")

            is_rate_limited = response.status_code == 429 or (
                response.status_code == 403
                and self.last_rate_limit.remaining == 0
            )
            if is_rate_limited:
                if attempt < attempts - 1 and response.status_code == 429:
                    retry_after = response.headers.get("retry-after")
                    delay = (
                        float(retry_after)
                        if retry_after and retry_after.replace(".", "", 1).isdigit()
                        else self._retry_policy.backoff_seconds * (2**attempt)
                    )
                    await asyncio.sleep(delay)
                    continue
                metrics_registry.record_provider_request(
                    provider=self._provider_name,
                    outcome="rate_limited",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )
                raise ProviderRateLimitError(
                    f"Rate limit exceeded for {path}",
                    reset_at=self.last_rate_limit.reset_at,
                )

            if response.status_code in self._retry_policy.retry_statuses and attempt < attempts - 1:
                jitter = random.uniform(0.0, self._retry_policy.jitter_seconds)
                await asyncio.sleep(self._retry_policy.backoff_seconds * (2**attempt) + jitter)
                continue

            if response.is_error:
                metrics_registry.record_provider_request(
                    provider=self._provider_name,
                    outcome="error",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )
                raise ProviderResponseError(
                    f"Provider returned HTTP {response.status_code} for {path}"
                )

            try:
                decoded = response.json()
                metrics_registry.record_provider_request(
                    provider=self._provider_name,
                    outcome="ok",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )
                return decoded
            except ValueError as exc:
                metrics_registry.record_provider_request(
                    provider=self._provider_name,
                    outcome="error",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )
                raise ProviderResponseError(f"Invalid JSON payload from {path}: {exc}") from exc

        raise ProviderResponseError(f"Exhausted retries for {path}")
