import logging
import ssl

from redis.asyncio import Redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RedisManager:
    """Manages the asynchronous Redis client lifecycle (local Redis and Upstash TLS)."""

    def __init__(self) -> None:
        self._client: Redis | None = None

    def get_client(self) -> Redis:
        """Return an initialized async Redis client."""
        if self._client is None:
            settings = get_settings()
            url = settings.redis_url.strip()
            kwargs: dict[str, object] = {
                "encoding": "utf-8",
                "decode_responses": True,
                "socket_connect_timeout": settings.redis_socket_connect_timeout_seconds,
                "socket_timeout": settings.redis_socket_timeout_seconds,
                "retry_on_timeout": True,
                "health_check_interval": 30,
            }
            if url.lower().startswith("rediss://") and "ssl_cert_reqs" not in url.lower():
                kwargs["ssl_cert_reqs"] = ssl.CERT_REQUIRED
            self._client = Redis.from_url(url, **kwargs)
        return self._client

    async def ping(self) -> tuple[bool, str | None]:
        """Check Redis connectivity using PING."""
        try:
            client = self.get_client()
            pong = await client.ping()
            return bool(pong), None if pong else "Redis PING returned falsy"
        except Exception as exc:
            logger.warning("Redis health check failed: %s", type(exc).__name__)
            return False, f"Redis unavailable ({type(exc).__name__})"

    async def close(self) -> None:
        """Close the async Redis client connection pool."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None


redis_manager = RedisManager()


async def get_redis_client() -> Redis:
    """FastAPI dependency returning the managed async Redis client."""
    return redis_manager.get_client()
