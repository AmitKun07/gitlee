import hashlib
import logging
import time
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

from app.cache.redis import redis_manager
from app.core.config import Settings

logger = logging.getLogger(__name__)
_REDIS_COOLDOWN_UNTIL: float = 0.0


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Outcome of evaluating a fixed-window Redis rate limit."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


def get_client_ip_hash(request: Request, settings: Settings) -> str:
    """Return a SHA-256 truncated hash of the client IP without storing raw IPs."""
    client_host = request.client.host if request.client else "unknown"
    if settings.gitlee_trusted_proxy_headers:
        cf_connecting_ip = (request.headers.get("cf-connecting-ip") or "").strip()
        forwarded_for = request.headers.get("x-forwarded-for") or ""
        first_xff = forwarded_for.split(",", 1)[0].strip() if forwarded_for else ""
        real_ip = (request.headers.get("x-real-ip") or "").strip()
        client_host = cf_connecting_ip or first_xff or real_ip or client_host
    return hashlib.sha256(client_host.encode("utf-8")).hexdigest()[:16]


async def check_rate_limit(
    *,
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int = 60,
    enabled: bool = True,
) -> RateLimitResult:
    """Increment and verify a Redis-backed fixed-window counter safely."""
    global _REDIS_COOLDOWN_UNTIL
    if not enabled or limit <= 0:
        return RateLimitResult(
            allowed=True,
            limit=limit,
            remaining=limit,
            retry_after_seconds=0,
        )

    now = time.monotonic()
    if now < _REDIS_COOLDOWN_UNTIL:
        return RateLimitResult(
            allowed=True,
            limit=limit,
            remaining=limit,
            retry_after_seconds=0,
        )

    key = f"gitlee:v1:ratelimit:{scope}:{identifier}"
    try:
        client = redis_manager.get_client()
        count = int(await client.incr(key))
        ttl = int(await client.ttl(key))
        if ttl < 0:
            await client.expire(key, window_seconds)
            ttl = window_seconds
        remaining = max(0, limit - count)
        return RateLimitResult(
            allowed=count <= limit,
            limit=limit,
            remaining=remaining,
            retry_after_seconds=max(1, ttl),
        )
    except Exception as exc:
        # Fail open on transient Redis outage with short cooldown to avoid repeated TCP stalls
        _REDIS_COOLDOWN_UNTIL = time.monotonic() + 15.0
        logger.warning("Rate-limit check skipped for scope '%s': %s", scope, type(exc).__name__)
        return RateLimitResult(
            allowed=True,
            limit=limit,
            remaining=limit,
            retry_after_seconds=0,
        )


def raise_rate_limit_exceeded(result: RateLimitResult, detail: str) -> None:
    """Raise HTTP 429 with standard Retry-After header."""
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=detail,
        headers={"Retry-After": str(result.retry_after_seconds)},
    )
