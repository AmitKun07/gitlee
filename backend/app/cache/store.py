import json
import logging
from typing import Any

from app.cache.redis import RedisManager, redis_manager

logger = logging.getLogger(__name__)


class CacheStore:
    """JSON-backed Redis cache helper with graceful degradation on cache faults."""

    def __init__(self, manager: RedisManager = redis_manager) -> None:
        self._manager = manager

    async def get_json(self, key: str) -> Any | None:
        """Fetch and decode a JSON payload from Redis, returning None on miss or error."""
        try:
            raw = await self._manager.get_client().get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.warning("Redis GET failed for key %s: %s", key, exc)
            return None

    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> bool:
        """Serialize a JSON payload into Redis with an explicit TTL."""
        try:
            encoded = json.dumps(value, default=str)
            await self._manager.get_client().set(key, encoded, ex=ttl_seconds)
            return True
        except Exception as exc:
            logger.warning("Redis SET failed for key %s: %s", key, exc)
            return False

    async def delete(self, key: str) -> bool:
        """Remove a key from Redis."""
        try:
            await self._manager.get_client().delete(key)
            return True
        except Exception as exc:
            logger.warning("Redis DELETE failed for key %s: %s", key, exc)
            return False

    async def delete_pattern(self, pattern: str) -> int:
        """Delete keys matching a glob pattern using SCAN without blocking Redis."""
        try:
            client = self._manager.get_client()
            keys = [key async for key in client.scan_iter(match=pattern, count=100)]
            if not keys:
                return 0
            return int(await client.delete(*keys))
        except Exception as exc:
            logger.warning("Redis pattern DELETE failed for %s: %s", pattern, exc)
            return 0

    async def acquire_lock(self, key: str, token: str, ttl_seconds: int) -> bool:
        """Acquire a short-lived distributed idempotency lock via SET NX EX."""
        try:
            acquired = await self._manager.get_client().set(
                key, token, ex=ttl_seconds, nx=True
            )
            return bool(acquired)
        except Exception as exc:
            logger.warning("Redis lock acquisition failed for key %s: %s", key, exc)
            return False
