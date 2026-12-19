from datetime import UTC, datetime
from typing import Any

from app.tasks.celery_app import celery_app


@celery_app.task(name="gitlee.tasks.ping")
def ping_task(message: str = "pong") -> dict[str, Any]:
    """Simple verification task returning a JSON-serializable payload."""
    return {
        "status": "ok",
        "message": message,
        "timestamp": datetime.now(UTC).isoformat(),
    }


@celery_app.task(name="gitlee.tasks.heartbeat")
def heartbeat_task() -> dict[str, Any]:
    """Periodic Celery Beat heartbeat task."""
    return {
        "status": "alive",
        "task": "gitlee.tasks.heartbeat",
        "timestamp": datetime.now(UTC).isoformat(),
    }
