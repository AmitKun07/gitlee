import argparse
import json
import os
import sys
from typing import Any
from urllib.parse import urlparse

from app.core.config import Settings, resolve_environment_selection
from app.core.logging import sanitize_log_text


def _safe_endpoint_info(raw_url: str, *, default_port: int) -> tuple[str, int, str]:
    parsed = urlparse(raw_url.strip())
    host = parsed.hostname or "unknown"
    try:
        port = parsed.port or default_port
    except ValueError:
        port = default_port
    scheme = (parsed.scheme or "unknown").lower()
    return host, port, scheme


def _detect_os_overrides(env_keys: tuple[str, ...]) -> list[str]:
    return [key for key in env_keys if (os.environ.get(key) or "").strip()]


def collect_environment_diagnostics(
    settings: Settings | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Collect non-sensitive configuration diagnostics without exposing credentials."""
    os_overrides = _detect_os_overrides(("DATABASE_URL", "DIRECT_DATABASE_URL", "REDIS_URL"))
    try:
        selection = resolve_environment_selection()
    except Exception as exc:
        return False, {
            "valid": False,
            "gitlee_env": (os.environ.get("GITLEE_ENV") or "development").strip().lower(),
            "selected_env_file": None,
            "os_overrides": os_overrides,
            "error": sanitize_log_text(str(exc)),
        }

    try:
        resolved = settings or Settings()
    except Exception as exc:
        return False, {
            "valid": False,
            "gitlee_env": selection.mode,
            "selected_env_file": selection.source_label,
            "os_overrides": os_overrides,
            "error": sanitize_log_text(str(exc)),
        }

    db_host, db_port, _ = _safe_endpoint_info(resolved.async_database_url, default_port=5432)
    alembic_host, alembic_port, _ = _safe_endpoint_info(
        resolved.alembic_database_url, default_port=5432
    )
    redis_host, redis_port, redis_scheme = _safe_endpoint_info(
        resolved.redis_url, default_port=6379
    )

    db_connect = resolved.async_database_connect_args
    db_tls_enabled = bool(db_connect.get("ssl"))
    db_pooled_mode = db_connect.get("statement_cache_size") == 0
    redis_tls_enabled = redis_scheme == "rediss"

    is_prod = resolved.gitlee_env == "production" or resolved.environment == "production"
    required_vars = {
        "DATABASE_URL": bool(resolved.database_url) if is_prod else True,
        "DIRECT_DATABASE_URL": bool(resolved.direct_database_url),
        "REDIS_URL": bool(
            "redis_url" in resolved.model_fields_set or os.environ.get("REDIS_URL")
        )
        if is_prod
        else True,
        "CORS_ORIGINS": bool(resolved.cors_origins)
        and not any(o.strip() == "*" for o in resolved.cors_origins),
        "GITHUB_TOKEN": bool(resolved.github_token),
        "GITLEE_MAINTENANCE_TOKEN": resolved.gitlee_maintenance_token is not None,
    }

    payload: dict[str, Any] = {
        "valid": True,
        "gitlee_env": resolved.gitlee_env,
        "environment": resolved.environment,
        "selected_env_file": resolved.selected_env_source,
        "os_overrides": os_overrides,
        "required_variables_present": required_vars,
        "database": {
            "host": db_host,
            "port": db_port,
            "alembic_host": alembic_host,
            "alembic_port": alembic_port,
            "tls_enabled": db_tls_enabled,
            "pooled_mode": db_pooled_mode,
            "pool_size": resolved.db_pool_size,
            "max_overflow": resolved.db_max_overflow,
        },
        "redis": {
            "host": redis_host,
            "port": redis_port,
            "tls_enabled": redis_tls_enabled,
            "single_db": resolved.is_single_db_redis,
            "celery_beat_enabled": resolved.gitlee_celery_beat_enabled,
            "celery_worker_concurrency": resolved.gitlee_celery_worker_concurrency,
        },
    }
    return True, payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect active Gitlee backend environment safely without printing secrets."
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    valid, report = collect_environment_diagnostics()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("=== Gitlee Environment Diagnostics ===")
        print(f"Status          : {'VALID' if valid else 'INVALID'}")
        print(f"GITLEE_ENV      : {report.get('gitlee_env')}")
        if "environment" in report:
            print(f"ENVIRONMENT     : {report['environment']}")
        print(f"Env File        : {report.get('selected_env_file')}")
        overrides = report.get("os_overrides") or []
        if overrides:
            joined = ",".join(f"Env:{k}" for k in overrides)
            print(
                "WARNING         : Active shell OS variables override .env file "
                f"({', '.join(overrides)}). Clear stale vars with: "
                f"Remove-Item {joined} -ErrorAction SilentlyContinue"
            )
        if not valid:
            print(f"Error           : {report.get('error')}")
            return 1

        req = report["required_variables_present"]
        db = report["database"]
        rd = report["redis"]
        print(
            "Required Vars   : "
            + ", ".join(f"{k}={'set' if v else 'unset'}" for k, v in req.items())
        )
        print(
            f"Database        : {db['host']}:{db['port']} "
            f"(TLS={db['tls_enabled']}, Pooled={db['pooled_mode']}, "
            f"Pool={db['pool_size']}+{db['max_overflow']})"
        )
        print(f"Alembic Target  : {db['alembic_host']}:{db['alembic_port']}")
        print(
            f"Redis           : {rd['host']}:{rd['port']} "
            f"(TLS={rd['tls_enabled']}, SingleDB={rd['single_db']}, "
            f"Beat={rd['celery_beat_enabled']}, Concurrency={rd['celery_worker_concurrency']})"
        )

    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
