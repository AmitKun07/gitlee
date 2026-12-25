import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

import app.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def enforce_migration_safety(settings: Settings) -> None:
    """Block accidental Alembic runs in production without explicit opt-in confirmation."""
    is_prod = settings.gitlee_env == "production" or settings.environment == "production"
    if is_prod and not settings.gitlee_allow_production_migration:
        raise RuntimeError(
            "Refusing to run Alembic migrations in production mode without explicit opt-in. "
            "Set GITLEE_ALLOW_PRODUCTION_MIGRATION=true after verifying database backups."
        )


def get_database_url() -> str:
    """Resolve the async PostgreSQL migration URL (prefers direct non-pooled URL)."""
    return get_settings().alembic_database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    settings = get_settings()
    enforce_migration_safety(settings)
    context.configure(
        url=settings.alembic_database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Execute migrations synchronously against a live database connection."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async engine and run migrations inside an async context."""
    settings = get_settings()
    enforce_migration_safety(settings)
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = settings.alembic_database_url

    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=settings.alembic_database_connect_args,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
