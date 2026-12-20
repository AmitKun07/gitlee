import json
import re
from typing import Any

from app.ai.context.limits import CHARS_PER_TOKEN_ESTIMATE, MAX_UNTRUSTED_FIELD_CHARS
from app.ai.schemas import GroundedDeveloperContext

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_DISALLOWED_DELIMITERS_RE = re.compile(
    r"</?\s*(?:gitlee_developer_context_json|system|assistant|developer|instructions?)\s*>"
    r"|<\|[^|>]{1,40}\|>",
    re.IGNORECASE,
)
_INJECTION_PATTERNS_RE = re.compile(
    r"\b(?:ignore\s+(?:all\s+)?previous\s+instructions|"
    r"disregard\s+(?:all\s+)?prior\s+instructions|"
    r"override\s+system\s+prompt|"
    r"act\s+as\s+system)\b",
    re.IGNORECASE,
)
_SENSITIVE_KEY_MARKERS = (
    "token",
    "secret",
    "password",
    "api_key",
    "apikey",
    "authorization",
    "database_url",
    "redis_url",
    "credential",
    "email",
)


def sanitize_untrusted_text(value: str, *, max_length: int = MAX_UNTRUSTED_FIELD_CHARS) -> str:
    """Strip control characters, normalize whitespace, and neutralize delimiter spoofing."""
    cleaned = _CONTROL_CHARS_RE.sub("", value)
    cleaned = _DISALLOWED_DELIMITERS_RE.sub("[redacted-tag]", cleaned)
    cleaned = _INJECTION_PATTERNS_RE.sub("[redacted-instruction]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_length:
        return cleaned[: max_length - 3].rstrip() + "..."
    return cleaned


def strip_sensitive_fields(payload: Any) -> Any:
    """Recursively drop sensitive keys and sanitize untrusted strings inside JSON data."""
    if isinstance(payload, dict):
        result: dict[str, Any] = {}
        for key, val in payload.items():
            key_lower = str(key).lower()
            if any(marker in key_lower for marker in _SENSITIVE_KEY_MARKERS):
                continue
            result[str(key)] = strip_sensitive_fields(val)
        return result
    if isinstance(payload, list):
        return [strip_sensitive_fields(item) for item in payload]
    if isinstance(payload, str):
        return sanitize_untrusted_text(payload, max_length=500)
    return payload


def estimate_tokens(text: str) -> int:
    """Conservative character-based token estimate independent of vendor tokenizers."""
    if not text:
        return 0
    return max(1, (len(text) + CHARS_PER_TOKEN_ESTIMATE - 1) // CHARS_PER_TOKEN_ESTIMATE)


def enforce_context_budget(
    context: GroundedDeveloperContext,
    *,
    max_tokens: int,
) -> GroundedDeveloperContext:
    """Trim secondary context lists deterministically until serialized size fits budget."""
    working = context.model_copy(deep=True)
    truncated = False

    def _serialize_len(ctx: GroundedDeveloperContext) -> int:
        return len(json.dumps(ctx.model_dump(mode="json"), separators=(",", ":")))

    max_chars = max(512, max_tokens * CHARS_PER_TOKEN_ESTIMATE)
    while _serialize_len(working) > max_chars:
        if len(working.insights) > 3:
            working.insights = working.insights[:-1]
            truncated = True
        elif len(working.github.get("top_repositories", [])) > 3:
            working.github["top_repositories"] = working.github["top_repositories"][:-1]
            truncated = True
        elif len(working.trend_comparisons) > 2:
            working.trend_comparisons = working.trend_comparisons[:-1]
            truncated = True
        elif len(working.insights) > 1:
            working.insights = working.insights[:-1]
            truncated = True
        elif len(working.limitations) > 2:
            working.limitations = working.limitations[:-1]
            truncated = True
        else:
            break

    working.truncated = truncated
    working.estimated_tokens = estimate_tokens(
        json.dumps(working.model_dump(mode="json"), separators=(",", ":"))
    )
    return working
