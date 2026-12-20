from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from app.ai.conversation.schemas import (
    ConversationDetail,
    ConversationMessageItem,
    ConversationSummary,
)
from app.cache.keys import CacheKeys, CacheTTL
from app.cache.store import CacheStore

MAX_CONVERSATIONS_PER_SLUG = 50
MAX_MESSAGES_PER_CONVERSATION = 80


class ConversationNotFoundError(Exception):
    """Raised when a conversation does not exist for the specified developer slug."""


class ConversationRepository:
    """Ephemeral Redis-backed conversation store scoped strictly by developer_slug."""

    def __init__(
        self,
        cache: CacheStore | None = None,
        ttl: CacheTTL | None = None,
        session_scope_id: UUID | None = None,
    ) -> None:
        self._cache = cache
        self._ttl = ttl or CacheTTL()
        self.session_scope_id = session_scope_id if isinstance(session_scope_id, UUID) else None
        self._mem_items: dict[str, dict[str, object]] = {}
        self._mem_index: dict[str, list[str]] = {}

    async def _read_json(self, key: str) -> object | None:
        if self._cache is not None:
            val = await self._cache.get_json(key)
            if val is not None:
                return val
        return self._mem_items.get(key)

    async def _write_json(self, key: str, payload: dict[str, object]) -> None:
        stored_in_redis = False
        if self._cache is not None:
            stored_in_redis = await self._cache.set_json(
                key, payload, self._ttl.ai_conversation_seconds
            )
        if not stored_in_redis:
            self._mem_items[key] = payload

    async def _delete_key(self, key: str) -> None:
        if self._cache is not None:
            await self._cache.delete(key)
        self._mem_items.pop(key, None)

    async def _get_index(self, slug: str) -> list[str]:
        idx_key = CacheKeys.ai_conversation_index(slug, session_id=self.session_scope_id)
        if self._cache is not None:
            raw = await self._cache.get_json(idx_key)
            if isinstance(raw, list):
                return [str(x) for x in raw]
        return list(self._mem_index.get(idx_key, []))

    async def _save_index(self, slug: str, ids: list[str]) -> None:
        idx_key = CacheKeys.ai_conversation_index(slug, session_id=self.session_scope_id)
        trimmed = ids[:MAX_CONVERSATIONS_PER_SLUG]
        stored = False
        if self._cache is not None:
            stored = await self._cache.set_json(
                idx_key, trimmed, self._ttl.ai_conversation_seconds
            )
        if not stored:
            self._mem_index[idx_key] = trimmed

    async def create_conversation(
        self,
        *,
        developer_slug: str,
        title: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> ConversationDetail:
        """Create and index a new ephemeral conversation bound to developer_slug."""
        slug = developer_slug.strip().lower()
        conv_id = uuid4()
        now = datetime.now(UTC)
        resolved_title = (title or "").strip() or "Developer Coach Session"
        detail = ConversationDetail(
            id=conv_id,
            developer_slug=slug,
            title=resolved_title[:140],
            from_date=from_date,
            to_date=to_date,
            message_count=0,
            created_at=now,
            updated_at=now,
            messages=[],
        )
        item_key = CacheKeys.ai_conversation(
            slug, str(conv_id), session_id=self.session_scope_id
        )
        await self._write_json(item_key, detail.model_dump(mode="json"))

        existing_ids = await self._get_index(slug)
        updated_ids = [str(conv_id), *[cid for cid in existing_ids if cid != str(conv_id)]]
        await self._save_index(slug, updated_ids)
        return detail

    async def get_conversation(
        self,
        *,
        developer_slug: str,
        conversation_id: UUID,
    ) -> ConversationDetail:
        """Fetch conversation only when developer_slug matches its bound workspace."""
        slug = developer_slug.strip().lower()
        item_key = CacheKeys.ai_conversation(
            slug, str(conversation_id), session_id=self.session_scope_id
        )
        raw = await self._read_json(item_key)
        if not isinstance(raw, dict):
            raise ConversationNotFoundError(
                f"Conversation '{conversation_id}' not found for developer '{slug}'."
            )
        detail = ConversationDetail.model_validate(raw)
        if detail.developer_slug.lower() != slug:
            raise ConversationNotFoundError(
                f"Conversation '{conversation_id}' not found for developer '{slug}'."
            )
        return detail

    async def list_conversations(self, *, developer_slug: str) -> list[ConversationSummary]:
        """List non-expired conversations for developer_slug ordered newest-updated first."""
        slug = developer_slug.strip().lower()
        ids = await self._get_index(slug)
        summaries: list[ConversationSummary] = []
        valid_ids: list[str] = []

        for cid in ids:
            raw = await self._read_json(
                CacheKeys.ai_conversation(slug, cid, session_id=self.session_scope_id)
            )
            if not isinstance(raw, dict):
                continue
            detail = ConversationDetail.model_validate(raw)
            if detail.developer_slug.lower() != slug:
                continue
            valid_ids.append(cid)
            summaries.append(
                ConversationSummary(
                    id=detail.id,
                    developer_slug=detail.developer_slug,
                    title=detail.title,
                    from_date=detail.from_date,
                    to_date=detail.to_date,
                    message_count=len(detail.messages),
                    created_at=detail.created_at,
                    updated_at=detail.updated_at,
                )
            )

        if len(valid_ids) != len(ids):
            await self._save_index(slug, valid_ids)
        summaries.sort(key=lambda item: item.updated_at, reverse=True)
        return summaries

    async def append_messages(
        self,
        *,
        developer_slug: str,
        conversation_id: UUID,
        new_messages: list[ConversationMessageItem],
        title_override: str | None = None,
    ) -> ConversationDetail:
        """Append validated messages atomically while bounding retention length."""
        detail = await self.get_conversation(
            developer_slug=developer_slug, conversation_id=conversation_id
        )
        combined = [*detail.messages, *new_messages][-MAX_MESSAGES_PER_CONVERSATION:]
        now = datetime.now(UTC)
        next_title = detail.title
        if title_override and detail.title == "Developer Coach Session":
            next_title = title_override[:140]
        updated = detail.model_copy(
            update={
                "title": next_title,
                "messages": combined,
                "message_count": len(combined),
                "updated_at": now,
            }
        )
        await self._write_json(
            CacheKeys.ai_conversation(
                detail.developer_slug, str(conversation_id), session_id=self.session_scope_id
            ),
            updated.model_dump(mode="json"),
        )
        return updated

    async def clear_messages(
        self,
        *,
        developer_slug: str,
        conversation_id: UUID,
    ) -> ConversationDetail:
        """Remove all messages from a conversation while preserving its metadata."""
        detail = await self.get_conversation(
            developer_slug=developer_slug, conversation_id=conversation_id
        )
        updated = detail.model_copy(
            update={
                "messages": [],
                "message_count": 0,
                "updated_at": datetime.now(UTC),
            }
        )
        await self._write_json(
            CacheKeys.ai_conversation(
                detail.developer_slug, str(conversation_id), session_id=self.session_scope_id
            ),
            updated.model_dump(mode="json"),
        )
        return updated

    async def delete_conversation(
        self,
        *,
        developer_slug: str,
        conversation_id: UUID,
    ) -> None:
        """Delete a conversation scoped strictly to developer_slug."""
        slug = developer_slug.strip().lower()
        # Verify ownership scope first
        await self.get_conversation(developer_slug=slug, conversation_id=conversation_id)
        await self._delete_key(
            CacheKeys.ai_conversation(
                slug, str(conversation_id), session_id=self.session_scope_id
            )
        )
        existing = await self._get_index(slug)
        await self._save_index(slug, [cid for cid in existing if cid != str(conversation_id)])
