import json
import re
from typing import Any

from app.integrations.base import IntegrationError


class AIError(IntegrationError):
    """Base error raised by the Gitlee AI layer."""


class AIDisabledError(AIError):
    """Raised when AI capabilities are disabled in configuration."""


class AIProviderUnavailableError(AIError):
    """Raised when the configured AI backend is unreachable or misconfigured."""


class AITimeoutError(AIError):
    """Raised when an AI provider request exceeds configured timeout bounds."""


class AIRateLimitError(AIError):
    """Raised when an AI provider or internal guardrail enforces rate limits."""


class AIResponseValidationError(AIError):
    """Raised when raw model output cannot be parsed or fails schema validation."""


_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse strict JSON object from model output, stripping optional markdown fences."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise AIResponseValidationError("AI provider returned an empty response.")

    cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
    except ValueError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end <= start:
            raise AIResponseValidationError(
                "AI provider response did not contain a valid JSON object."
            ) from None
        try:
            parsed = json.loads(cleaned[start : end + 1])
        except ValueError as exc:
            raise AIResponseValidationError(
                f"Failed to decode JSON object from AI provider: {exc}"
            ) from exc

    if not isinstance(parsed, dict):
        raise AIResponseValidationError("AI provider response root must be a JSON object.")
    return parsed
