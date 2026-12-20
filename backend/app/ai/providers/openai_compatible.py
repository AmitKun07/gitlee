import time
from typing import Any

import httpx

from app.ai.providers.base import (
    AIProviderUnavailableError,
    AIRateLimitError,
    AITimeoutError,
    extract_json_object,
)
from app.ai.schemas import AIChatMessage, AIModelMetadata, AIProviderHealth, AITokenUsage
from app.integrations.base import (
    BaseHTTPClient,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderNotFoundError,
    ProviderRateLimitError,
    ProviderResponseError,
    RetryPolicy,
)


class OpenAICompatibleProvider:
    """Async AI provider adapter targeting /v1/chat/completions compatible APIs."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 60.0,
        enabled: bool = True,
        allow_private_hosts: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._model = model
        self._api_key = api_key
        self._enabled = enabled
        self._client = BaseHTTPClient(
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            retry_policy=RetryPolicy(max_retries=1, backoff_seconds=0.5, jitter_seconds=0.15),
            allow_private_hosts=allow_private_hosts,
            transport=transport,
            provider_name="openai_compatible",
        )

    @property
    def name(self) -> str:
        return "openai_compatible"

    @property
    def model(self) -> str:
        return self._model

    def _auth_headers(self) -> dict[str, str]:
        if not self._api_key:
            raise AIProviderUnavailableError(
                "GITLEE_AI_API_KEY is required for the openai_compatible provider."
            )
        return {"Authorization": f"Bearer {self._api_key}"}

    async def generate_structured(
        self,
        messages: list[AIChatMessage],
        *,
        max_tokens: int | None = None,
    ) -> tuple[dict[str, Any], AIModelMetadata]:
        """Invoke /v1/chat/completions and return parsed JSON + token usage."""
        headers = self._auth_headers()
        started = time.perf_counter()
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        try:
            raw = await self._client.request_json(
                "POST",
                "/v1/chat/completions",
                json_body=payload,
                headers=headers,
            )
        except ProviderConnectionError as exc:
            if isinstance(exc.__cause__, httpx.TimeoutException):
                raise AITimeoutError(f"AI provider request timed out: {exc}") from exc
            raise AIProviderUnavailableError(f"Unable to reach AI provider: {exc}") from exc
        except ProviderRateLimitError as exc:
            raise AIRateLimitError(str(exc)) from exc
        except (ProviderAuthenticationError, ProviderNotFoundError, ProviderResponseError) as exc:
            raise AIProviderUnavailableError(
                f"AI provider rejected completion request: {exc}"
            ) from exc

        if not isinstance(raw, dict):
            raise AIProviderUnavailableError("Unexpected response shape from chat completions.")

        choices = raw.get("choices")
        if not isinstance(choices, list) or not choices:
            raise AIProviderUnavailableError("AI provider returned no completion choices.")

        first = choices[0]
        msg = first.get("message") if isinstance(first, dict) else None
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, str):
            raise AIProviderUnavailableError("AI provider returned non-text completion content.")

        parsed = extract_json_object(content)
        usage_raw = raw.get("usage")
        usage: AITokenUsage | None = None
        if isinstance(usage_raw, dict):
            pt = usage_raw.get("prompt_tokens")
            ct = usage_raw.get("completion_tokens")
            tt = usage_raw.get("total_tokens")
            usage = AITokenUsage(
                prompt_tokens=int(pt) if isinstance(pt, int) else None,
                completion_tokens=int(ct) if isinstance(ct, int) else None,
                total_tokens=int(tt) if isinstance(tt, int) else None,
            )

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return parsed, AIModelMetadata(
            provider=self.name,
            model=self._model,
            usage=usage,
            latency_ms=elapsed_ms,
        )

    async def check_availability(self) -> AIProviderHealth:
        """Verify configuration without leaking API credentials."""
        if not self._enabled:
            return AIProviderHealth(
                enabled=False,
                provider=self.name,
                model=self._model,
                available=False,
                detail="AI Coach is disabled in backend configuration.",
            )
        if not self._api_key:
            return AIProviderHealth(
                enabled=True,
                provider=self.name,
                model=self._model,
                available=False,
                detail="Missing GITLEE_AI_API_KEY configuration.",
            )
        return AIProviderHealth(
            enabled=True,
            provider=self.name,
            model=self._model,
            available=True,
            detail="Configured for OpenAI-compatible API endpoint.",
        )

    async def aclose(self) -> None:
        await self._client.aclose()
