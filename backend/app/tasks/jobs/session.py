import asyncio
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.repositories.session import AnonymousSessionRepository
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _purge_expired_sessions_async() -> dict[str, Any]:
    settings = get_settings()
    engine = create_async_engine(
        settings.async_database_url,
        poolclass=NullPool,
        connect_args=settings.async_database_connect_args,
    )
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    try:
        async with session_factory() as session:
            repo = AnonymousSessionRepository(session)
            purged = await repo.purge_expired_or_revoked()
            await session.commit()
            logger.info("Purged %d expired or revoked anonymous sessions", purged)
            return {"status": "ok", "purged_sessions": purged}
    finally:
        await engine.dispose()


@celery_app.task(name="gitlee.tasks.cleanup_expired_sessions")
def cleanup_expired_sessions_task() -> dict[str, Any]:
    """Periodic Celery task removing expired/revoked anonymous browser sessions."""
    return asyncio.run(_purge_expired_sessions_async())
