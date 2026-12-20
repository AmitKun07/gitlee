import time
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from app.ai.context.builder import GroundedContextBuilder
from app.ai.conversation.guardrails import (
    apply_hallucination_guardrails,
    enforce_ai_rate_limit,
    validate_and_clean_user_message,
)
from app.ai.conversation.history import to_bounded_chat_history
from app.ai.conversation.repository import ConversationRepository
from app.ai.conversation.schemas import (
    ConversationDetail,
    ConversationMessageItem,
    ConversationSummary,
    ConversationTurnResponse,
    SingleTurnChatResponse,
)
from app.ai.interfaces import AIProviderProtocol
from app.ai.prompts import build_coach_messages, validate_and_hydrate_response
from app.ai.providers.base import AIDisabledError, AIRateLimitError, AITimeoutError
from app.ai.schemas import AIChatMessage, AIModelMetadata, AIProviderHealth
from app.ai.tools import (
    get_activity_trends,
    get_developer_insights,
    get_github_analytics,
    get_leetcode_analytics,
)
from app.cache.store import CacheStore
from app.core.config import Settings, get_settings
from app.core.metrics import metrics_registry
from app.intelligence import IntelligenceService
from app.repositories.exceptions import ProfileNotFoundError
from app.services.analytics import AnalyticsService


class AIConversationService:
    """Orchestrates grounded developer coaching conversations, tools, and guardrails."""

    def __init__(
        self,
        *,
        provider: AIProviderProtocol,
        context_builder: GroundedContextBuilder,
        conversation_repo: ConversationRepository,
        analytics_service: AnalyticsService,
        intelligence_service: IntelligenceService,
        cache: CacheStore | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._provider = provider
        self._context_builder = context_builder
        self._conv_repo = conversation_repo
        self._analytics = analytics_service
        self._intelligence = intelligence_service
        self._cache = cache
        self._settings = settings or get_settings()

    def _ensure_enabled(self) -> None:
        if not self._settings.gitlee_ai_enabled:
            raise AIDisabledError(
                "Gitlee AI Coach is currently disabled (set GITLEE_AI_ENABLED=true to enable)."
            )

    def _session_id(self) -> UUID | None:
        val = getattr(self._conv_repo, "session_scope_id", None)
        return val if isinstance(val, UUID) else None

    async def get_status(self) -> AIProviderHealth:
        """Report current AI availability without leaking API secrets."""
        return await self._provider.check_availability()

    async def list_conversations(self, *, developer_slug: str) -> list[ConversationSummary]:
        """List conversations scoped to developer_slug (works even if AI disabled for read)."""
        return await self._conv_repo.list_conversations(developer_slug=developer_slug)

    async def create_conversation(
        self,
        *,
        developer_slug: str,
        title: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> ConversationDetail:
        """Create a conversation only for an existing Gitlee developer profile."""
        clean_slug = developer_slug.strip().lower()
        overview = await self._analytics.get_overview(
            clean_slug, from_date=from_date, to_date=to_date
        )
        if overview is None:
            raise ProfileNotFoundError(f"Developer profile '{clean_slug}' not found")
        return await self._conv_repo.create_conversation(
            developer_slug=clean_slug,
            title=title,
            from_date=from_date,
            to_date=to_date,
        )

    async def get_conversation(
        self, *, developer_slug: str, conversation_id: UUID
    ) -> ConversationDetail:
        """Fetch conversation detail verifying developer_slug scope."""
        return await self._conv_repo.get_conversation(
            developer_slug=developer_slug, conversation_id=conversation_id
        )

    async def delete_conversation(
        self, *, developer_slug: str, conversation_id: UUID
    ) -> None:
        """Delete a conversation owned by developer_slug."""
        await self._conv_repo.delete_conversation(
            developer_slug=developer_slug, conversation_id=conversation_id
        )

    async def clear_messages(
        self, *, developer_slug: str, conversation_id: UUID
    ) -> ConversationDetail:
        """Clear messages inside a conversation scoped to developer_slug."""
        return await self._conv_repo.clear_messages(
            developer_slug=developer_slug, conversation_id=conversation_id
        )

    async def _dispatch_domain_tools(
        self,
        *,
        slug: str,
        question: str,
        from_date: date | None,
        to_date: date | None,
    ) -> None:
        """Warm domain-relevant cached views via allowlisted internal tools."""
        q = question.lower()
        if "github" in q:
            await get_github_analytics(
                self._analytics, slug, from_date=from_date, to_date=to_date
            )
        if "leetcode" in q or "difficulty" in q or "problem" in q:
            await get_leetcode_analytics(
                self._analytics, slug, from_date=from_date, to_date=to_date
            )
        if "trend" in q or "compar" in q or "week" in q or "month" in q:
            await get_activity_trends(
                self._analytics, slug, from_date=from_date, to_date=to_date
            )
        await get_developer_insights(
            self._intelligence, slug, from_date=from_date, to_date=to_date
        )

    async def _invoke_provider(
        self, prompt_messages: list[AIChatMessage]
    ) -> tuple[dict[str, object], AIModelMetadata]:
        started = time.perf_counter()
        provider_name = self._provider.name
        try:
            raw_output, model_meta = await self._provider.generate_structured(prompt_messages)
        except AITimeoutError:
            metrics_registry.record_ai_call(
                provider=provider_name,
                outcome="timeout",
                duration_ms=(time.perf_counter() - started) * 1000.0,
            )
            raise
        except AIRateLimitError:
            metrics_registry.record_ai_call(
                provider=provider_name,
                outcome="rate_limit",
                duration_ms=(time.perf_counter() - started) * 1000.0,
            )
            raise
        except Exception:
            metrics_registry.record_ai_call(
                provider=provider_name,
                outcome="error",
                duration_ms=(time.perf_counter() - started) * 1000.0,
            )
            raise

        total_tokens = model_meta.usage.total_tokens if model_meta.usage else None
        metrics_registry.record_ai_call(
            provider=provider_name,
            outcome="ok",
            duration_ms=(time.perf_counter() - started) * 1000.0,
            total_tokens=total_tokens,
        )
        return raw_output, model_meta

    async def chat(
        self,
        *,
        developer_slug: str,
        message: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> SingleTurnChatResponse:
        """Answer a single-turn developer question grounded strictly in Gitlee context."""
        self._ensure_enabled()
        clean_slug = developer_slug.strip().lower()
        clean_question = validate_and_clean_user_message(
            message, max_chars=self._settings.gitlee_ai_max_input_chars
        )
        await enforce_ai_rate_limit(
            cache=self._cache,
            scope_key=clean_slug,
            limit_per_minute=self._settings.gitlee_ai_rate_limit_requests_per_minute,
            session_id=self._session_id(),
        )

        context = await self._context_builder.build_context(
            clean_slug, from_date=from_date, to_date=to_date
        )
        if context is None:
            raise ProfileNotFoundError(f"Developer profile '{clean_slug}' not found")

        await self._dispatch_domain_tools(
            slug=clean_slug,
            question=clean_question,
            from_date=from_date,
            to_date=to_date,
        )
        prompt_messages = build_coach_messages(
            context=context,
            user_message=clean_question,
            history=None,
            max_history_messages=self._settings.gitlee_ai_max_history_messages,
        )
        raw_output, model_meta = await self._invoke_provider(prompt_messages)
        validated = validate_and_hydrate_response(
            raw_output=raw_output,
            context=context,
            model_metadata=model_meta,
        )
        guarded = apply_hallucination_guardrails(response=validated, context=context)

        return SingleTurnChatResponse(
            developer_slug=clean_slug,
            question=clean_question,
            response=guarded,
            context_generated_at=context.context_generated_at,
            context_truncated=context.truncated,
        )

    async def send_message(
        self,
        *,
        developer_slug: str,
        conversation_id: UUID,
        message: str,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> ConversationTurnResponse:
        """Process a conversational turn with bounded history and fresh grounded context."""
        self._ensure_enabled()
        clean_slug = developer_slug.strip().lower()
        clean_question = validate_and_clean_user_message(
            message, max_chars=self._settings.gitlee_ai_max_input_chars
        )
        await enforce_ai_rate_limit(
            cache=self._cache,
            scope_key=clean_slug,
            limit_per_minute=self._settings.gitlee_ai_rate_limit_requests_per_minute,
            session_id=self._session_id(),
        )

        detail = await self._conv_repo.get_conversation(
            developer_slug=clean_slug, conversation_id=conversation_id
        )
        eff_from = from_date or detail.from_date
        eff_to = to_date or detail.to_date

        context = await self._context_builder.build_context(
            clean_slug, from_date=eff_from, to_date=eff_to
        )
        if context is None:
            raise ProfileNotFoundError(f"Developer profile '{clean_slug}' not found")

        await self._dispatch_domain_tools(
            slug=clean_slug,
            question=clean_question,
            from_date=eff_from,
            to_date=eff_to,
        )
        history_msgs = to_bounded_chat_history(
            detail.messages,
            max_messages=self._settings.gitlee_ai_max_history_messages,
        )
        prompt_messages = build_coach_messages(
            context=context,
            user_message=clean_question,
            history=history_msgs,
            max_history_messages=self._settings.gitlee_ai_max_history_messages,
        )
        raw_output, model_meta = await self._invoke_provider(prompt_messages)
        validated = validate_and_hydrate_response(
            raw_output=raw_output,
            context=context,
            model_metadata=model_meta,
        )
        guarded = apply_hallucination_guardrails(response=validated, context=context)

        now = datetime.now(UTC)
        user_msg = ConversationMessageItem(
            id=uuid4(),
            role="user",
            content=clean_question,
            created_at=now,
        )
        assistant_msg = ConversationMessageItem(
            id=uuid4(),
            role="assistant",
            content=guarded.answer,
            structured_response=guarded,
            model_metadata=model_meta,
            created_at=datetime.now(UTC),
        )
        await self._conv_repo.append_messages(
            developer_slug=clean_slug,
            conversation_id=conversation_id,
            new_messages=[user_msg, assistant_msg],
            title_override=clean_question[:80],
        )

        return ConversationTurnResponse(
            conversation_id=conversation_id,
            developer_slug=clean_slug,
            user_message=user_msg,
            assistant_message=assistant_msg,
            response=guarded,
        )
