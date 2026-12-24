import ssl
import time
from typing import Any

from celery import Celery, signals
from celery.schedules import crontab

from app.core.config import get_settings
from app.core.correlation import reset_operation, reset_request_id, set_operation, set_request_id
from app.core.logging import configure_logging
from app.core.metrics import metrics_registry

settings = get_settings()

_broker_url = settings.resolved_celery_broker_url
_backend_url = settings.resolved_celery_result_backend

celery_app = Celery(
    "gitlee",
    broker=_broker_url,
    backend=_backend_url,
    include=["app.tasks.jobs.health", "app.tasks.jobs.sync", "app.tasks.jobs.session"],
)

def build_beat_schedule(enabled: bool) -> dict[str, dict[str, Any]]:
    """Return recurring Beat schedule when enabled, or empty when GH Actions owns cron."""
    if not enabled:
        return {}
    return {
        "gitlee-periodic-heartbeat": {
            "task": "gitlee.tasks.heartbeat",
            "schedule": crontab(minute="*/15"),
        },
        "gitlee-cleanup-expired-sessions": {
            "task": "gitlee.tasks.cleanup_expired_sessions",
            "schedule": crontab(minute="10"),
        },
    }


_beat_schedule: dict[str, dict[str, Any]] = build_beat_schedule(
    settings.gitlee_celery_beat_enabled
)

_tls_options: dict[str, Any] = {}
if _broker_url.lower().startswith("rediss://"):
    _tls_options["broker_use_ssl"] = {"ssl_cert_reqs": ssl.CERT_REQUIRED}
if _backend_url.lower().startswith("rediss://"):
    _tls_options["redis_backend_use_ssl"] = {"ssl_cert_reqs": ssl.CERT_REQUIRED}

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_concurrency=settings.gitlee_celery_worker_concurrency,
    worker_max_tasks_per_child=50,
    task_soft_time_limit=120,
    task_time_limit=180,
    broker_connection_retry_on_startup=True,
    broker_transport_options={
        "visibility_timeout": 3600,
        "socket_timeout": settings.redis_socket_timeout_seconds,
        "socket_connect_timeout": settings.redis_socket_connect_timeout_seconds,
        "retry_on_timeout": True,
    },
    result_expires=3600,
    beat_schedule=_beat_schedule,
    **_tls_options,
)

_TASK_CONTEXTS: dict[str, tuple[float, Any, Any]] = {}


@signals.setup_logging.connect
def _configure_celery_logging(**_: Any) -> None:
    cfg = get_settings()
    configure_logging(
        cfg.log_level,
        service="gitlee-celery",
        environment=cfg.environment,
        log_format=cfg.log_format,
    )


@signals.task_prerun.connect
def _on_task_prerun(task_id: str | None = None, task: Any = None, **_: Any) -> None:
    name = getattr(task, "name", "unknown")
    req_token = set_request_id(task_id or "-")
    op_token = set_operation(f"celery.{name}")
    if task_id:
        _TASK_CONTEXTS[task_id] = (time.perf_counter(), req_token, op_token)
    metrics_registry.record_celery_task(task=name, outcome="started")


@signals.task_postrun.connect
def _on_task_postrun(
    task_id: str | None = None,
    task: Any = None,
    state: str | None = None,
    **_: Any,
) -> None:
    name = getattr(task, "name", "unknown")
    duration_ms: float | None = None
    if task_id and task_id in _TASK_CONTEXTS:
        started, req_token, op_token = _TASK_CONTEXTS.pop(task_id)
        duration_ms = (time.perf_counter() - started) * 1000.0
        reset_operation(op_token)
        reset_request_id(req_token)
    outcome = (state or "completed").lower()
    metrics_registry.record_celery_task(task=name, outcome=outcome, duration_ms=duration_ms)


@signals.task_retry.connect
def _on_task_retry(sender: Any = None, **_: Any) -> None:
    name = getattr(sender, "name", "unknown")
    metrics_registry.record_celery_task(task=name, outcome="retried")


@signals.task_failure.connect
def _on_task_failure(sender: Any = None, **_: Any) -> None:
    name = getattr(sender, "name", "unknown")
    metrics_registry.record_celery_task(task=name, outcome="failed")
