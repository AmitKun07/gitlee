import json
import logging
from typing import Any

from app.cache.redis import RedisManager, redis_manager
from app.core.metrics import metrics_registry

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
                metrics_registry.record_cache_op(op="get", outcome="miss")
                return None
            metrics_registry.record_cache_op(op="get", outcome="hit")
            return json.loads(raw)
        except Exception as exc:
            metrics_registry.record_cache_op(op="get", outcome="error")
            logger.warning("Redis GET failed for key %s: %s", key, type(exc).__name__)
            return None

    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> bool:
        """Serialize a JSON payload into Redis with an explicit TTL."""
        try:
            encoded = json.dumps(value, default=str)
            await self._manager.get_client().set(key, encoded, ex=ttl_seconds)
            metrics_registry.record_cache_op(op="set", outcome="ok")
            return True
        except Exception as exc:
            metrics_registry.record_cache_op(op="set", outcome="error")
            logger.warning("Redis SET failed for key %s: %s", key, type(exc).__name__)
            return False

    async def delete(self, key: str) -> bool:
        """Remove a key from Redis."""
        try:
            await self._manager.get_client().delete(key)
            metrics_registry.record_cache_op(op="delete", outcome="ok")
            return True
        except Exception as exc:
            metrics_registry.record_cache_op(op="delete", outcome="error")
            logger.warning("Redis DELETE failed for key %s: %s", key, type(exc).__name__)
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

    async def increment_counter(self, key: str, ttl_seconds: int) -> int | None:
        """Increment a rate-limit counter in Redis and ensure a bounded expiry window."""
        try:
            client = self._manager.get_client()
            count = int(await client.incr(key))
            if count == 1:
                await client.expire(key, ttl_seconds)
            return count
        except Exception as exc:
            logger.warning("Redis counter increment failed for key %s: %s", key, exc)
            return None
