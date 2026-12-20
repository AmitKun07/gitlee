import asyncio
import json
import logging
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.cache.store import CacheStore
from app.core.config import Settings
from app.core.correlation import get_request_id, normalize_request_id
from app.core.error_tracking import report_exception, scrub_error_payload
from app.core.logging import configure_logging, sanitize_log_text
from app.core.metrics import metrics_registry
from app.integrations.base import BaseHTTPClient
from app.main import create_app
from app.tasks.celery_app import celery_app


def test_secret_redaction_and_json_log_formatting() -> None:
    sample = (
        "Cookie gitlee_session=secret_tok_123 Bearer abcdefghijk123 "
        "postgresql+asyncpg://gitlee:mysecret@db:5432/gitlee ghp_1234567890abcdef"
    )
    scrubbed = sanitize_log_text(sample)
    assert "secret_tok_123" not in scrubbed
    assert "abcdefghijk123" not in scrubbed
    assert "mysecret" not in scrubbed
    assert "ghp_1234567890abcdef" not in scrubbed

    payload = scrub_error_payload(
        {
            "cookie": "gitlee_session=raw123",
            "api_key": "sk-secret12345678",
            "messages": [{"role": "user", "content": "private"}],
            "path": "/api/v1/profiles",
        }
    )
    assert payload["cookie"] == "[REDACTED]"
    assert payload["api_key"] == "[REDACTED]"
    assert payload["messages"] == "[REDACTED]"
    assert payload["path"] == "/api/v1/profiles"

    configure_logging("INFO", service="gitlee-test", environment="production", log_format="json")
    root = logging.getLogger()
    assert len(root.handlers) == 1
    record = logging.LogRecord(
        name="gitlee.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Connected to redis://:redispass@localhost:6379/0",
        args=(),
        exc_info=None,
    )
    root.handlers[0].filters[0].filter(record)
    formatted = json.loads(root.handlers[0].format(record))
    assert formatted["severity"] == "INFO"
    assert formatted["service"] == "gitlee-test"
    assert formatted["environment"] == "production"
    assert "redispass" not in formatted["message"]

    assert (
        report_exception(
            exc=RuntimeError("boom"),
            operation="test.op",
            request_id="req-1234",
            settings=Settings(),
        )
        is False
    )


def test_normalize_request_id_rejects_newline_injection() -> None:
    assert normalize_request_id("req-abc_123.xy") == "req-abc_123.xy"
    generated = normalize_request_id("bad\nheader\rvalue")
    assert "\n" not in generated and len(generated) == 32


@pytest.mark.asyncio
async def test_request_correlation_concurrent_isolation_health_and_metrics() -> None:
    metrics_registry.reset()
    test_app = create_app()

    with (
        patch("app.services.health.check_database_health", AsyncMock(return_value=(True, None))),
        patch("app.services.health.redis_manager.ping", AsyncMock(return_value=(True, None))),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=test_app), base_url="http://localhost:8000"
        ) as client:
            r1, r2 = await asyncio.gather(
                client.get("/health", headers={"X-Request-ID": "corr-alpha-111"}),
                client.get("/health/live", headers={"X-Request-ID": "corr-beta-222"}),
            )
            assert r1.status_code == 200
            assert r2.status_code == 200
            assert r1.headers["x-request-id"] == "corr-alpha-111"
            assert r1.headers["x-correlation-id"] == "corr-alpha-111"
            assert r2.headers["x-request-id"] == "corr-beta-222"
            assert get_request_id() is None

            # Record cache, provider, and AI metric samples
            fake_redis = AsyncMock()
            fake_redis.get.return_value = json.dumps({"ok": True})
            cache = CacheStore(manager=AsyncMock(get_client=lambda: fake_redis))
            assert await cache.get_json("gitlee:v1:test") == {"ok": True}

            http_client = BaseHTTPClient(
                base_url="https://api.github.com",
                provider_name="github",
                transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": 1})),
            )
            await http_client.request_json("GET", "/rate_limit")
            await http_client.aclose()

            metrics_registry.record_celery_task(
                task="gitlee.tasks.heartbeat", outcome="succeeded", duration_ms=12.4
            )
            metrics_registry.record_ai_call(
                provider="mock", outcome="ok", duration_ms=8.1, total_tokens=150
            )

            prom = await client.get("/metrics")
            assert prom.status_code == 200
            body = prom.text
            assert "gitlee_http_requests_total" in body
            assert "gitlee_cache_operations_total" in body
            assert "gitlee_provider_requests_total" in body
            assert "gitlee_celery_tasks_total" in body
            assert "gitlee_ai_requests_total" in body
            assert "gitlee_ai_tokens_total" in body
            assert "gitlee_db_pool_size" in body


def test_celery_operational_reliability_configuration() -> None:
    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.task_reject_on_worker_lost is True
    assert celery_app.conf.worker_prefetch_multiplier == 1
    assert celery_app.conf.task_soft_time_limit == 120
    assert celery_app.conf.task_time_limit == 180
    assert celery_app.conf.task_serializer == "json"
