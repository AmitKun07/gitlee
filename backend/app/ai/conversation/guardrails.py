from uuid import UUID

from app.ai.context.limits import MAX_USER_MESSAGE_CHARS
from app.ai.context.sanitizer import sanitize_untrusted_text
from app.ai.providers.base import AIRateLimitError
from app.ai.schemas import AIResponse, GroundedDeveloperContext
from app.cache.keys import CacheKeys
from app.cache.store import CacheStore

RATE_LIMIT_WINDOW_SECONDS = 60


def validate_and_clean_user_message(
    raw_message: str, *, max_chars: int = MAX_USER_MESSAGE_CHARS
) -> str:
    """Ensure non-empty bounded question text after sanitization."""
    stripped = raw_message.strip()
    if not stripped:
        raise ValueError("Message cannot be empty.")
    if len(stripped) > max_chars:
        raise ValueError(f"Message exceeds maximum allowed length of {max_chars} characters.")
    cleaned = sanitize_untrusted_text(stripped, max_length=max_chars)
    if not cleaned:
        raise ValueError("Message contains no usable text after sanitization.")
    return cleaned


async def enforce_ai_rate_limit(
    *,
    cache: CacheStore | None,
    scope_key: str,
    limit_per_minute: int,
    session_id: UUID | None = None,
) -> None:
    """Apply bounded per-minute Redis counter rate limiting when configured."""
    if cache is None or limit_per_minute <= 0:
        return
    redis_key = CacheKeys.ai_rate_limit(scope_key, session_id=session_id)
    count = await cache.increment_counter(redis_key, ttl_seconds=RATE_LIMIT_WINDOW_SECONDS)
    if count is not None and count > limit_per_minute:
        raise AIRateLimitError(
            f"AI Coach rate limit exceeded ({limit_per_minute} requests/minute). "
            "Please wait briefly."
        )


def apply_hallucination_guardrails(
    *,
    response: AIResponse,
    context: GroundedDeveloperContext,
) -> AIResponse:
    """Verify final AIResponse strictly preserves data coverage notices and never drops caveats."""
    obs_days = int(context.consistency.get("observed_coverage_days") or 0)
    unavailable = list(response.unavailable_information)
    limitations = list(response.limitations)

    if obs_days == 0:
        notice = (
            "No synchronized provider coverage intersects the requested date range; "
            "activity metrics and trends cannot be calculated."
        )
        if notice not in unavailable:
            unavailable.insert(0, notice)
        if notice not in limitations:
            limitations.insert(0, notice)

    for lim in context.limitations:
        if lim not in limitations:
            limitations.append(lim)

    return response.model_copy(
        update={
            "unavailable_information": list(dict.fromkeys(unavailable)),
            "limitations": list(dict.fromkeys(limitations)),
        }
    )
