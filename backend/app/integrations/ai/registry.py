from typing import AsyncIterator, List

from app.core.config import Settings, get_settings
from app.core.exceptions import ServiceUnavailableError
from app.integrations.ai.base import AIProvider, AIRequest, AIResponse, AIStreamChunk
from app.integrations.ai.providers.anthropic_provider import AnthropicProvider
from app.integrations.ai.providers.gemini_provider import GeminiProvider
from app.integrations.ai.providers.jarvis_provider import JarvisProvider
from app.integrations.ai.providers.ollama_provider import OllamaProvider
from app.integrations.ai.providers.openai_provider import OpenAIProvider


class UnconfiguredAIProvider(AIProvider):
    """Explicit placeholder provider when AI_PROVIDER=none. Never fabricates AI output."""

    provider_name = "none"

    def is_configured(self) -> bool:
        return False

    def default_model(self) -> str:
        return ""

    def setup_hint(self) -> str:
        return (
            "No AI provider is currently enabled. Set AI_PROVIDER (openai, anthropic, gemini, or ollama) "
            "and the corresponding API key or endpoint in backend/.env."
        )

    async def generate(self, request: AIRequest) -> AIResponse:
        raise ServiceUnavailableError(
            "AI provider is not configured. Add an API key in backend/.env to enable live AI generation.",
            code="AI_PROVIDER_NOT_CONFIGURED",
            details={"provider": self.provider_name, "hint": self.setup_hint()},
        )

    async def stream(self, request: AIRequest) -> AsyncIterator[AIStreamChunk]:
        raise ServiceUnavailableError(
            "AI provider is not configured. Add an API key in backend/.env to enable live AI generation.",
            code="AI_PROVIDER_NOT_CONFIGURED",
            details={"provider": self.provider_name, "hint": self.setup_hint()},
        )
        yield AIStreamChunk(delta="", done=True)


SUPPORTED_PROVIDERS: List[str] = ["jarvis", "openai", "anthropic", "gemini", "ollama"]


def get_ai_provider(settings: Settings | None = None) -> AIProvider:
    cfg = settings or get_settings()
    name = cfg.AI_PROVIDER.strip().lower()

    if name == "jarvis":
        return JarvisProvider(model=cfg.AI_MODEL)
    if name == "openai":
        return OpenAIProvider(api_key=cfg.OPENAI_API_KEY, model=cfg.AI_MODEL)
    if name == "anthropic":
        return AnthropicProvider(api_key=cfg.ANTHROPIC_API_KEY, model=cfg.AI_MODEL)
    if name == "gemini":
        return GeminiProvider(api_key=cfg.GEMINI_API_KEY, model=cfg.AI_MODEL)
    if name == "ollama":
        return OllamaProvider(base_url=cfg.OLLAMA_BASE_URL, model=cfg.AI_MODEL)
    return UnconfiguredAIProvider()
