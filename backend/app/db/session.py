import asyncio
import logging
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def build_async_engine() -> AsyncEngine:
    """Create the SQLAlchemy async engine configured from settings."""
    settings = get_settings()
    return create_async_engine(
        settings.async_database_url,
        echo=settings.db_echo,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_pre_ping=True,
        connect_args=settings.async_database_connect_args,
    )


engine: AsyncEngine = build_async_engine()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session for FastAPI dependency injection."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database_health() -> tuple[bool, str | None]:
    """Verify PostgreSQL connectivity using a lightweight SELECT 1 probe."""
    try:
        async def _probe() -> None:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))

        await asyncio.wait_for(_probe(), timeout=5.0)
        return True, None
    except Exception as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return False, f"Database unavailable ({type(exc).__name__})"


async def close_database() -> None:
    """Dispose of the SQLAlchemy async engine connection pool."""
    await engine.dispose()
