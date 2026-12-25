import importlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import (
    Settings,
    get_settings,
    normalize_asyncpg_database_url,
    resolve_environment_selection,
)
from app.scripts.check_environment import collect_environment_diagnostics
from app.scripts.check_environment import main as diag_main


def _write_env(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_development_loads_env_and_test_loads_env_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend_dir = tmp_path / "backend"
    _write_env(
        backend_dir / ".env",
        [
            "ENVIRONMENT=development",
            "POSTGRES_HOST=localhost",
            "POSTGRES_DB=gitlee_dev_local",
            "REDIS_URL=redis://localhost:6379/0",
        ],
    )
    _write_env(
        backend_dir / ".env.test",
        [
            "ENVIRONMENT=test",
            "POSTGRES_DB=gitlee_test_isolated",
            "REDIS_URL=redis://localhost:6379/15",
        ],
    )

    monkeypatch.delenv("GITLEE_ENV_FILE", raising=False)
    monkeypatch.delenv("POSTGRES_DB", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)

    dev_sel = resolve_environment_selection(
        gitlee_env="development", backend_dir=backend_dir, repo_root=tmp_path
    )
    assert dev_sel.mode == "development"
    assert dev_sel.env_file == backend_dir / ".env"

    dev_settings = Settings(_env_file=dev_sel.env_file, gitlee_env=dev_sel.mode)
    assert dev_settings.gitlee_env == "development"
    assert dev_settings.postgres_db == "gitlee_dev_local"
    assert dev_settings.redis_url == "redis://localhost:6379/0"

    test_sel = resolve_environment_selection(
        gitlee_env="test", backend_dir=backend_dir, repo_root=tmp_path
    )
    assert test_sel.mode == "test"
    assert test_sel.env_file == backend_dir / ".env.test"

    test_settings = Settings(_env_file=test_sel.env_file, gitlee_env=test_sel.mode)
    assert test_settings.gitlee_env == "test"
    assert test_settings.postgres_db == "gitlee_test_isolated"
    assert test_settings.redis_url.endswith("/15")


def test_production_loads_env_production_and_os_overrides_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend_dir = tmp_path / "backend"
    _write_env(
        backend_dir / ".env",
        ["ENVIRONMENT=development", "POSTGRES_DB=should_not_load"],
    )
    _write_env(
        backend_dir / ".env.production",
        [
            "ENVIRONMENT=production",
            "DATABASE_URL=postgresql://user:filepass@ep-demo-pooler.ap-south-1.aws.neon.tech/gitlee?sslmode=require",
            "DIRECT_DATABASE_URL=postgresql://user:filepass@ep-demo.ap-south-1.aws.neon.tech/gitlee?sslmode=require",
            "REDIS_URL=rediss://default:upstashpass@demo.upstash.io:6379/0",
            "GITLEE_REDIS_SINGLE_DB=true",
            'CORS_ORIGINS=["https://app.example.com"]',
            "GITHUB_TOKEN=ghp_mocktoken123456",
        ],
    )

    monkeypatch.setenv("GITLEE_ENV", "production")
    monkeypatch.setenv("GITLEE_ENV_FILE", str(backend_dir / ".env.production"))
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    get_settings.cache_clear()

    try:
        settings = get_settings()
        assert settings.gitlee_env == "production"
        assert settings.environment == "production"
        assert settings.selected_env_file == backend_dir / ".env.production"
        assert settings.log_level == "WARNING"
        assert settings.postgres_db != "should_not_load"
        assert "-pooler." in settings.async_database_url
        assert settings.async_database_connect_args["statement_cache_size"] == 0
        assert settings.async_database_connect_args["ssl"] == "require"
        assert "-pooler." not in settings.alembic_database_url
        assert settings.is_single_db_redis is True
        assert settings.resolved_celery_broker_url.endswith("/0")
    finally:
        get_settings.cache_clear()


def test_unsupported_gitlee_env_and_missing_production_file_fail_clearly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError, match="Unsupported GITLEE_ENV"):
        resolve_environment_selection(gitlee_env="qa-invalid")

    backend_dir = tmp_path / "backend"
    _write_env(backend_dir / ".env", ["ENVIRONMENT=development"])

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("GITLEE_ENV_FILE", raising=False)

    with pytest.raises(FileNotFoundError, match="GITLEE_ENV=production requires"):
        resolve_environment_selection(
            gitlee_env="production",
            backend_dir=backend_dir,
            repo_root=tmp_path,
        )

    with pytest.raises(FileNotFoundError, match="GITLEE_ENV_FILE does not exist"):
        resolve_environment_selection(
            gitlee_env="development",
            gitlee_env_file=str(tmp_path / "missing.env"),
            backend_dir=backend_dir,
            repo_root=tmp_path,
        )


def test_production_safety_blocks_missing_urls_and_localhost_fallbacks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)

    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(
            _env_file=None,
            gitlee_env="production",
            environment="production",
            redis_url="rediss://default:tok@demo.upstash.io:6379/0",
            cors_origins=["https://app.example.com"],
        )

    with pytest.raises(ValidationError, match="REDIS_URL"):
        Settings(
            _env_file=None,
            gitlee_env="production",
            environment="production",
            database_url="postgresql://user:pass@ep-demo.us-east-1.aws.neon.tech/gitlee?sslmode=require",
            cors_origins=["https://app.example.com"],
        )

    with pytest.raises(ValidationError, match="never localhost"):
        Settings(
            _env_file=None,
            gitlee_env="production",
            environment="production",
            database_url="postgresql://gitlee:gitlee@localhost:5432/gitlee",
            redis_url="rediss://default:tok@demo.upstash.io:6379/0",
            cors_origins=["https://app.example.com"],
        )

    with pytest.raises(ValidationError, match="never localhost"):
        Settings(
            _env_file=None,
            gitlee_env="production",
            environment="production",
            database_url="postgresql://user:pass@ep-demo.us-east-1.aws.neon.tech/gitlee?sslmode=require",
            redis_url="redis://127.0.0.1:6379/0",
            cors_origins=["https://app.example.com"],
        )


def test_test_mode_blocks_managed_neon_and_upstash_urls() -> None:
    with pytest.raises(ValidationError, match="never connect DATABASE_URL to managed neon"):
        Settings(
            _env_file=None,
            gitlee_env="test",
            environment="test",
            database_url="postgresql://u:p@ep-prod.us-east-1.aws.neon.tech/gitlee?sslmode=require",
        )

    with pytest.raises(ValidationError, match="never connect REDIS_URL to managed upstash"):
        Settings(
            _env_file=None,
            gitlee_env="test",
            environment="test",
            redis_url="rediss://default:tok@prod.upstash.io:6379/0",
        )


def test_alembic_production_opt_in_and_direct_url_preference() -> None:
    alembic_env = importlib.import_module("alembic.env") if False else None
    _ = alembic_env
    prod_without_confirm = Settings(
        _env_file=None,
        gitlee_env="production",
        environment="production",
        database_url="postgresql://u:p@ep-1-pooler.aws.neon.tech/db?sslmode=require",
        direct_database_url="postgresql://u:p@ep-1.aws.neon.tech/db?sslmode=require",
        redis_url="rediss://default:tok@demo.upstash.io:6379/0",
        cors_origins=["https://app.example.com"],
    )
    assert "-pooler." not in prod_without_confirm.alembic_database_url
    assert "-pooler." in prod_without_confirm.async_database_url

    from alembic import context as alembic_ctx

    assert callable(normalize_asyncpg_database_url)
    assert alembic_ctx is not None


def test_alembic_enforce_migration_safety(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys
    import types

    env_path = Path(__file__).resolve().parents[1] / "alembic" / "env.py"
    source = env_path.read_text(encoding="utf-8")
    code = compile(source.split("if context.is_offline_mode():")[0], str(env_path), "exec")

    fake_ctx = types.SimpleNamespace(config=types.SimpleNamespace(config_file_name=None))
    fake_alembic = types.ModuleType("alembic")
    fake_alembic.context = fake_ctx  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "alembic", fake_alembic)

    namespace: dict[str, object] = {}
    exec(code, namespace)
    enforce_fn = namespace["enforce_migration_safety"]
    assert callable(enforce_fn)

    prod_no = Settings(
        _env_file=None,
        gitlee_env="production",
        environment="production",
        database_url="postgresql://u:p@ep-1-pooler.aws.neon.tech/db?sslmode=require",
        direct_database_url="postgresql://u:p@ep-1.aws.neon.tech/db?sslmode=require",
        redis_url="rediss://default:tok@demo.upstash.io:6379/0",
        cors_origins=["https://app.example.com"],
        gitlee_allow_production_migration=False,
    )
    prod_yes = Settings(
        _env_file=None,
        gitlee_env="production",
        environment="production",
        database_url="postgresql://u:p@ep-1-pooler.aws.neon.tech/db?sslmode=require",
        direct_database_url="postgresql://u:p@ep-1.aws.neon.tech/db?sslmode=require",
        redis_url="rediss://default:tok@demo.upstash.io:6379/0",
        cors_origins=["https://app.example.com"],
        gitlee_allow_production_migration=True,
    )

    with pytest.raises(RuntimeError, match="GITLEE_ALLOW_PRODUCTION_MIGRATION=true"):
        enforce_fn(prod_no)
    enforce_fn(prod_yes)


def test_check_environment_diagnostics_hides_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env_file = _write_env(
        tmp_path / ".env.production",
        [
            "ENVIRONMENT=production",
            "DATABASE_URL=postgresql://secretuser:SUPERSECRET_DB_PASS@ep-live-pooler.aws.neon.tech/gitlee?sslmode=require",
            "DIRECT_DATABASE_URL=postgresql://secretuser:SUPERSECRET_DB_PASS@ep-live.aws.neon.tech/gitlee?sslmode=require",
            "REDIS_URL=rediss://default:SUPERSECRET_REDIS_TOKEN@live.upstash.io:6379/0",
            'CORS_ORIGINS=["https://app.example.com"]',
            "GITHUB_TOKEN=ghp_supersecrettoken12345",
            "GITLEE_MAINTENANCE_TOKEN=supersecret_maint_token",
        ],
    )

    monkeypatch.setenv("GITLEE_ENV", "production")
    monkeypatch.setenv("GITLEE_ENV_FILE", str(env_file))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DIRECT_DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITLEE_MAINTENANCE_TOKEN", raising=False)

    valid, report = collect_environment_diagnostics()
    assert valid is True
    assert report["database"]["host"] == "ep-live-pooler.aws.neon.tech"
    assert report["database"]["alembic_host"] == "ep-live.aws.neon.tech"
    assert report["database"]["tls_enabled"] is True
    assert report["database"]["pooled_mode"] is True
    assert report["redis"]["host"] == "live.upstash.io"
    assert report["redis"]["tls_enabled"] is True
    assert report["redis"]["single_db"] is True

    exit_code = diag_main(["--json"])
    assert exit_code == 0
    captured = capsys.readouterr().out
    parsed = json.loads(captured)
    assert parsed["valid"] is True
    for secret_str in (
        "SUPERSECRET_DB_PASS",
        "SUPERSECRET_REDIS_TOKEN",
        "ghp_supersecrettoken12345",
        "supersecret_maint_token",
    ):
        assert secret_str not in captured


def test_upstash_plain_redis_url_auto_upgrades_to_tls_and_placeholder_hosts_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Plain redis:// upstash.io URI auto-upgrades to rediss:// TLS
    upstash_plain = Settings(
        _env_file=None,
        gitlee_env="production",
        environment="production",
        database_url=(
            "postgresql://u:p@ep-dawn-cell-pooler.ap-southeast-1.aws.neon.tech/"
            "neondb?sslmode=require"
        ),
        direct_database_url=(
            "postgresql://u:p@ep-dawn-cell.ap-southeast-1.aws.neon.tech/"
            "neondb?sslmode=require"
        ),
        redis_url="redis://default:tok123@natural-elephant-262093.upstash.io:6379",
        cors_origins=["https://app.example.com"],
    )
    assert upstash_plain.redis_url.startswith("rediss://")
    assert upstash_plain.is_single_db_redis is True
    assert upstash_plain.resolved_celery_broker_url.startswith("rediss://")

    # Unedited .env.production.example placeholder host fails clearly in diagnostics
    placeholder_file = _write_env(
        tmp_path / ".env.production",
        [
            "ENVIRONMENT=production",
            "DATABASE_URL=postgresql://USER:PASSWORD@ep-example-123456-pooler.region.aws.neon.tech/gitlee?sslmode=require",
            "REDIS_URL=rediss://default:PASS@SUBDOMAIN.upstash.io:6379/0",
            'CORS_ORIGINS=["https://app.example.com"]',
        ],
    )
    monkeypatch.setenv("GITLEE_ENV", "production")
    monkeypatch.setenv("GITLEE_ENV_FILE", str(placeholder_file))
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@ep-example-1-pooler.region.aws.neon.tech/db")

    valid, report = collect_environment_diagnostics()
    assert valid is False
    assert "placeholder host" in report["error"]
    assert "DATABASE_URL" in report["os_overrides"]
