from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.context.builder import GroundedContextBuilder
from app.ai.conversation import (
    AIConversationService,
    ConversationNotFoundError,
    ConversationRepository,
)
from app.ai.conversation.schemas import (
    ConversationDetail,
    ConversationSummary,
    ConversationTurnResponse,
    CreateConversationRequest,
    SendMessageRequest,
    SingleTurnChatRequest,
    SingleTurnChatResponse,
)
from app.ai.factory import create_ai_provider
from app.ai.providers.base import (
    AIDisabledError,
    AIProviderUnavailableError,
    AIRateLimitError,
    AIResponseValidationError,
    AITimeoutError,
)
from app.ai.schemas import AIProviderHealth
from app.api.dependencies import get_current_session
from app.cache.store import CacheStore
from app.core.config import get_settings
from app.db.session import get_db_session
from app.intelligence import IntelligenceService
from app.models.session import AnonymousSession
from app.repositories.analytics import AnalyticsRepository
from app.repositories.exceptions import ProfileNotFoundError
from app.schemas.profile import SLUG_PATTERN
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/ai", tags=["ai"])


async def get_ai_status_service(
    session: AsyncSession = Depends(get_db_session),
) -> AsyncIterator[AIConversationService]:
    """Provide lightweight AIConversationService solely for reading provider availability."""
    settings = get_settings()
    cache = CacheStore()
    repo = AnalyticsRepository(session)
    analytics_svc = AnalyticsService(repository=repo, cache=cache)
    intelligence_svc = IntelligenceService(
        repository=repo, analytics_service=analytics_svc, cache=cache
    )
    context_builder = GroundedContextBuilder(
        analytics_service=analytics_svc,
        intelligence_service=intelligence_svc,
        cache=cache,
        max_context_tokens=settings.gitlee_ai_max_context_tokens,
    )
    provider = create_ai_provider(settings)
    try:
        yield AIConversationService(
            provider=provider,
            context_builder=context_builder,
            conversation_repo=ConversationRepository(cache=cache),
            analytics_service=analytics_svc,
            intelligence_service=intelligence_svc,
            cache=cache,
            settings=settings,
        )
    finally:
        await provider.aclose()


async def get_ai_conversation_service(
    session: AsyncSession = Depends(get_db_session),
    current_session: AnonymousSession = Depends(get_current_session),
) -> AsyncIterator[AIConversationService]:
    """Provide session-isolated AIConversationService with clean provider teardown."""
    settings = get_settings()
    cache = CacheStore()
    repo = AnalyticsRepository(session, session_scope_id=current_session.id)
    analytics_svc = AnalyticsService(repository=repo, cache=cache)
    intelligence_svc = IntelligenceService(
        repository=repo, analytics_service=analytics_svc, cache=cache
    )
    context_builder = GroundedContextBuilder(
        analytics_service=analytics_svc,
        intelligence_service=intelligence_svc,
        cache=cache,
        max_context_tokens=settings.gitlee_ai_max_context_tokens,
        session_scope_id=current_session.id,
    )
    provider = create_ai_provider(settings)
    try:
        yield AIConversationService(
            provider=provider,
            context_builder=context_builder,
            conversation_repo=ConversationRepository(
                cache=cache, session_scope_id=current_session.id
            ),
            analytics_service=analytics_svc,
            intelligence_service=intelligence_svc,
            cache=cache,
            settings=settings,
        )
    finally:
        await provider.aclose()


def _validate_slug(slug: str) -> str:
    cleaned = slug.strip().lower()
    if not cleaned or not SLUG_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="developer_slug must contain lowercase alphanumeric characters and hyphens only",
        )
    return cleaned


def _translate_ai_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AIDisabledError):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if isinstance(exc, AIProviderUnavailableError):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if isinstance(exc, AITimeoutError):
        return HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc))
    if isinstance(exc, AIRateLimitError):
        return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    if isinstance(exc, AIResponseValidationError):
        return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    if isinstance(exc, (ConversationNotFoundError, ProfileNotFoundError)):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        )
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get(
    "/status",
    response_model=AIProviderHealth,
    summary="Check AI Coach availability and configured provider status",
)
async def get_ai_status(
    service: AIConversationService = Depends(get_ai_status_service),
) -> AIProviderHealth:
    """Return whether AI Coach is enabled and if its provider responds cleanly."""
    return await service.get_status()


@router.post(
    "/chat",
    response_model=SingleTurnChatResponse,
    summary="Ask a single-turn grounded question to the AI Developer Coach",
)
async def single_turn_chat(
    payload: SingleTurnChatRequest,
    service: AIConversationService = Depends(get_ai_conversation_service),
) -> SingleTurnChatResponse:
    """Answer one question using sanitized Gitlee developer context."""
    try:
        return await service.chat(
            developer_slug=payload.developer_slug,
            message=payload.message,
            from_date=payload.from_date,
            to_date=payload.to_date,
        )
    except Exception as exc:
        raise _translate_ai_error(exc) from exc


@router.post(
    "/conversations",
    response_model=ConversationDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Create a workspace-scoped ephemeral AI Coach conversation",
)
async def create_conversation(
    payload: CreateConversationRequest,
    service: AIConversationService = Depends(get_ai_conversation_service),
) -> ConversationDetail:
    """Create a conversation scoped to an existing Gitlee developer slug."""
    try:
        return await service.create_conversation(
            developer_slug=payload.developer_slug,
            title=payload.title,
            from_date=payload.from_date,
            to_date=payload.to_date,
        )
    except Exception as exc:
        raise _translate_ai_error(exc) from exc


@router.get(
    "/conversations",
    response_model=list[ConversationSummary],
    summary="List conversations scoped to a developer slug",
)
async def list_conversations(
    developer_slug: str = Query(..., min_length=1, max_length=100),
    service: AIConversationService = Depends(get_ai_conversation_service),
) -> list[ConversationSummary]:
    """Return ephemeral conversations indexed under developer_slug."""
    slug = _validate_slug(developer_slug)
    return await service.list_conversations(developer_slug=slug)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetail,
    summary="Retrieve a conversation and its message history",
)
async def get_conversation(
    conversation_id: UUID,
    developer_slug: str = Query(..., min_length=1, max_length=100),
    service: AIConversationService = Depends(get_ai_conversation_service),
) -> ConversationDetail:
    """Retrieve a conversation verifying developer_slug scope."""
    slug = _validate_slug(developer_slug)
    try:
        return await service.get_conversation(
            developer_slug=slug, conversation_id=conversation_id
        )
    except Exception as exc:
        raise _translate_ai_error(exc) from exc


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a developer conversation",
)
async def delete_conversation(
    conversation_id: UUID,
    developer_slug: str = Query(..., min_length=1, max_length=100),
    service: AIConversationService = Depends(get_ai_conversation_service),
) -> Response:
    """Delete an ephemeral conversation scoped to developer_slug."""
    slug = _validate_slug(developer_slug)
    try:
        await service.delete_conversation(
            developer_slug=slug, conversation_id=conversation_id
        )
    except Exception as exc:
        raise _translate_ai_error(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationDetail,
    summary="Clear message history inside a conversation",
)
async def clear_conversation_messages(
    conversation_id: UUID,
    developer_slug: str = Query(..., min_length=1, max_length=100),
    service: AIConversationService = Depends(get_ai_conversation_service),
) -> ConversationDetail:
    """Clear messages while preserving the conversation container."""
    slug = _validate_slug(developer_slug)
    try:
        return await service.clear_messages(
            developer_slug=slug, conversation_id=conversation_id
        )
    except Exception as exc:
        raise _translate_ai_error(exc) from exc


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationTurnResponse,
    summary="Send a message to the AI Developer Coach inside a conversation",
)
async def send_conversation_message(
    conversation_id: UUID,
    payload: SendMessageRequest,
    service: AIConversationService = Depends(get_ai_conversation_service),
) -> ConversationTurnResponse:
    """Append a user question and return the validated grounded assistant reply."""
    try:
        return await service.send_message(
            developer_slug=payload.developer_slug,
            conversation_id=conversation_id,
            message=payload.message,
            from_date=payload.from_date,
            to_date=payload.to_date,
        )
    except Exception as exc:
        raise _translate_ai_error(exc) from exc
