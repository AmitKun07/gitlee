from typing import Any, Protocol

from app.ai.schemas import AIChatMessage, AIModelMetadata, AIProviderHealth


class AIProviderProtocol(Protocol):
    """Vendor-agnostic async interface for Gitlee AI Developer Coach providers."""

    @property
    def name(self) -> str: ...

    @property
    def model(self) -> str: ...

    async def generate_structured(
        self,
        messages: list[AIChatMessage],
        *,
        max_tokens: int | None = None,
    ) -> tuple[dict[str, Any], AIModelMetadata]: ...

    async def check_availability(self) -> AIProviderHealth: ...

    async def aclose(self) -> None: ...
