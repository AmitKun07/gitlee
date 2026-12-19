from app.cache.keys import CacheKeys, CacheTTL
from app.core.config import Settings, get_settings


def test_gitlee_project_configuration_defaults() -> None:
    get_settings.cache_clear()
    settings = Settings(_env_file=None)
    assert settings.app_name == "Gitlee API"
    assert settings.postgres_user == "gitlee"
    assert settings.postgres_password == "gitlee"
    assert settings.postgres_db == "gitlee"
    assert settings.resolved_celery_broker_url.endswith("/1")
    assert settings.resolved_celery_result_backend.endswith("/2")


def test_cache_keys_use_gitlee_prefix() -> None:
    assert CacheKeys.developer_profile("OctoCat") == "gitlee:v1:profile:octocat"
    assert (
        CacheKeys.github_contributions("OctoCat", "2026-01-01", "2026-12-31")
        == "gitlee:v1:github:contributions:octocat:2026-01-01:2026-12-31"
    )
    assert (
        CacheKeys.activity_calendar("OctoCat", "Asia/Kolkata")
        == "gitlee:v1:activity:calendar:octocat:Asia/Kolkata"
    )
    assert CacheKeys.sync_lock("GitHub", "OctoCat") == "gitlee:v1:sync:lock:github:octocat"
    assert CacheTTL().profile_seconds == 900
