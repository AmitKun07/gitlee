from app.tasks.celery_app import celery_app
from app.tasks.jobs.health import heartbeat_task, ping_task
from app.tasks.jobs.sync import build_sync_idempotency_key, sync_provider_task


def test_celery_json_configuration() -> None:
    assert celery_app.conf.task_serializer == "json"
    assert celery_app.conf.result_serializer == "json"
    assert "json" in celery_app.conf.accept_content
    assert "gitlee-periodic-heartbeat" in celery_app.conf.beat_schedule
    assert "app.tasks.jobs.sync" in celery_app.conf.include


def test_ping_and_heartbeat_tasks_direct() -> None:
    ping_result = ping_task.run("hello")
    assert ping_result["status"] == "ok"
    assert ping_result["message"] == "hello"

    beat_result = heartbeat_task.run()
    assert beat_result["status"] == "alive"
    assert beat_result["task"] == "gitlee.tasks.heartbeat"


def test_sync_provider_task_idempotency_and_retry_config() -> None:
    key = build_sync_idempotency_key("GitHub", "OctoCat", "2026121901")
    assert key == "gitlee:sync:github:octocat:2026121901"
    assert sync_provider_task.max_retries == 3
    assert sync_provider_task.acks_late is True

    result = sync_provider_task.run("github", "octocat", idempotency_key=key)
    assert result["status"] == "prepared"
    assert result["idempotency_key"] == key
