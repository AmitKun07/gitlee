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
    ProviderConnectionError,
    ProviderNotFoundError,
    ProviderRateLimitError,
    ProviderResponseError,
    RetryPolicy,
)


class OllamaProvider:
    """Async AI provider adapter for local or remote Ollama servers (/api/chat)."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float = 60.0,
        enabled: bool = True,
        allow_private_hosts: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._model = model
        self._enabled = enabled
        self._client = BaseHTTPClient(
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            retry_policy=RetryPolicy(max_retries=1, backoff_seconds=0.4, jitter_seconds=0.1),
            allow_private_hosts=allow_private_hosts,
            transport=transport,
            provider_name="ollama",
        )

    @property
    def name(self) -> str:
        return "ollama"

    @property
    def model(self) -> str:
        return self._model

    async def generate_structured(
        self,
        messages: list[AIChatMessage],
        *,
        max_tokens: int | None = None,
    ) -> tuple[dict[str, Any], AIModelMetadata]:
        """Call Ollama /api/chat with JSON format and return validated JSON + metadata."""
        started = time.perf_counter()
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2},
        }
        if max_tokens is not None:
            payload["options"]["num_predict"] = max_tokens

        try:
            raw = await self._client.request_json("POST", "/api/chat", json_body=payload)
        except ProviderConnectionError as exc:
            if isinstance(exc.__cause__, httpx.TimeoutException):
                raise AITimeoutError(f"Ollama request timed out: {exc}") from exc
            raise AIProviderUnavailableError(f"Unable to reach Ollama server: {exc}") from exc
        except ProviderRateLimitError as exc:
            raise AIRateLimitError(str(exc)) from exc
        except (ProviderNotFoundError, ProviderResponseError) as exc:
            raise AIProviderUnavailableError(
                f"Ollama rejected chat request for model '{self._model}': {exc}"
            ) from exc

        if not isinstance(raw, dict):
            raise AIProviderUnavailableError("Unexpected response shape from Ollama /api/chat.")

        message_obj = raw.get("message")
        content = message_obj.get("content") if isinstance(message_obj, dict) else None
        if not isinstance(content, str):
            raise AIProviderUnavailableError("Ollama response omitted assistant message content.")

        parsed = extract_json_object(content)
        prompt_tokens = raw.get("prompt_eval_count")
        completion_tokens = raw.get("eval_count")
        usage = AITokenUsage(
            prompt_tokens=int(prompt_tokens) if isinstance(prompt_tokens, int) else None,
            completion_tokens=(
                int(completion_tokens) if isinstance(completion_tokens, int) else None
            ),
            total_tokens=(
                int(prompt_tokens) + int(completion_tokens)
                if isinstance(prompt_tokens, int) and isinstance(completion_tokens, int)
                else None
            ),
        )
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return parsed, AIModelMetadata(
            provider=self.name,
            model=self._model,
            usage=usage,
            latency_ms=elapsed_ms,
        )

    async def check_availability(self) -> AIProviderHealth:
        """Probe Ollama /api/tags to check connectivity and whether the model is pulled."""
        if not self._enabled:
            return AIProviderHealth(
                enabled=False,
                provider=self.name,
                model=self._model,
                available=False,
                detail="AI Coach is disabled in backend configuration.",
            )
        try:
            tags = await self._client.request_json("GET", "/api/tags")
        except Exception as exc:
            return AIProviderHealth(
                enabled=True,
                provider=self.name,
                model=self._model,
                available=False,
                detail=f"Ollama server unreachable: {exc}",
            )

        models = tags.get("models", []) if isinstance(tags, dict) else []
        names = {
            str(entry.get("name", "")).strip()
            for entry in models
            if isinstance(entry, dict) and entry.get("name")
        }
        model_found = self._model in names or f"{self._model}:latest" in names
        return AIProviderHealth(
            enabled=True,
            provider=self.name,
            model=self._model,
            available=model_found,
            detail=(
                None
                if model_found
                else f"Ollama reachable, but model '{self._model}' is not listed in /api/tags."
            ),
        )

    async def aclose(self) -> None:
        await self._client.aclose()
