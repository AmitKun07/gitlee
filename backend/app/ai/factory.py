from app.ai.interfaces import AIProviderProtocol
from app.ai.providers.mock import MockAIProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.core.config import Settings, get_settings


def create_ai_provider(settings: Settings | None = None) -> AIProviderProtocol:
    """Instantiate the configured AI provider adapter without hardcoding credentials."""
    cfg = settings or get_settings()
    if cfg.gitlee_ai_provider == "ollama":
        return OllamaProvider(
            base_url=cfg.gitlee_ai_base_url,
            model=cfg.gitlee_ai_model,
            timeout_seconds=cfg.gitlee_ai_timeout_seconds,
            enabled=cfg.gitlee_ai_enabled,
            allow_private_hosts=cfg.gitlee_allow_private_ai_hosts,
        )
    if cfg.gitlee_ai_provider == "openai_compatible":
        secret = cfg.gitlee_ai_api_key.get_secret_value() if cfg.gitlee_ai_api_key else None
        return OpenAICompatibleProvider(
            base_url=cfg.gitlee_ai_base_url,
            model=cfg.gitlee_ai_model,
            api_key=secret,
            timeout_seconds=cfg.gitlee_ai_timeout_seconds,
            enabled=cfg.gitlee_ai_enabled,
            allow_private_hosts=cfg.gitlee_allow_private_ai_hosts,
        )
    return MockAIProvider(
        model=(
            cfg.gitlee_ai_model
            if cfg.gitlee_ai_provider == "mock"
            else "gitlee-deterministic-v1"
        ),
        enabled=cfg.gitlee_ai_enabled,
    )
