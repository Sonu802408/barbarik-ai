import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from app.core.exceptions import ServiceUnavailableError

_SECRET_PATTERN = re.compile(r"(AIza[0-9A-Za-z_\-]{10,}|sk-[0-9A-Za-z_\-]{10,})")


def _redact_secrets(text: str) -> str:
    return _SECRET_PATTERN.sub("[REDACTED]", text)


@dataclass(frozen=True)
class AIToolCall:
    id: str
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AIRequest:
    prompt: str
    system_prompt: Optional[str] = None
    messages: List[Dict[str, str]] = field(default_factory=list)
    attachments: List[Dict[str, str]] = field(default_factory=list)
    tools: List[Dict[str, Any]] = field(default_factory=list)
    tool_messages: List[Dict[str, Any]] = field(default_factory=list)
    temperature: float = 0.3
    max_tokens: int = 2048
    timeout_seconds: float = 60.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def resolved_messages(self) -> List[Dict[str, str]]:
        """Return normalized non-system chat turns ending with the user prompt if provided."""
        history = [
            {"role": m["role"], "content": m["content"]}
            for m in self.messages
            if m.get("role") in ("user", "assistant") and m.get("content")
        ]
        if self.prompt and (not history or history[-1]["role"] != "user" or history[-1]["content"] != self.prompt):
            history.append({"role": "user", "content": self.prompt})
        return history


@dataclass(frozen=True)
class AIResponse:
    provider: str
    model: str
    content: str
    usage: Dict[str, Any] = field(default_factory=dict)
    tool_calls: List[AIToolCall] = field(default_factory=list)
    raw_assistant_message: Any = None


@dataclass(frozen=True)
class AIStreamChunk:
    delta: str = ""
    done: bool = False
    provider: str = ""
    model: str = ""
    usage: Dict[str, Any] = field(default_factory=dict)


def raise_provider_http_error(provider: str, status_code: int, body_preview: str = "") -> None:
    """Translate upstream HTTP errors into explicit, non-fabricated BARBARIK AI errors."""
    safe_preview = _redact_secrets(body_preview)[:240]
    lowered = safe_preview.lower()

    if status_code in (401, 403) or (
        status_code == 400
        and ("api_key_invalid" in lowered or "api key not valid" in lowered or "invalid api key" in lowered)
    ):
        raise ServiceUnavailableError(
            f"Authentication failed for {provider} (HTTP {status_code}). Verify your API key in backend/.env.",
            code="AI_INVALID_API_KEY",
            details={"provider": provider, "status_code": status_code},
        )
    if status_code == 429 or "resource_exhausted" in lowered or "quota" in lowered:
        raise ServiceUnavailableError(
            f"{provider} rate or quota limit exceeded (HTTP {status_code}). Wait briefly or check billing/quota.",
            code="AI_RATE_LIMITED",
            details={"provider": provider, "status_code": status_code},
        )
    raise ServiceUnavailableError(
        f"{provider} API returned HTTP {status_code}.",
        code="AI_PROVIDER_ERROR",
        details={"provider": provider, "status_code": status_code, "preview": safe_preview},
    )


def translate_transport_error(provider: str, exc: Exception) -> ServiceUnavailableError:
    if isinstance(exc, httpx.TimeoutException):
        return ServiceUnavailableError(
            f"Request to {provider} timed out before completion.",
            code="AI_TIMEOUT",
            details={"provider": provider},
        )
    return ServiceUnavailableError(
        f"Unable to reach {provider} endpoint: {exc}",
        code="AI_PROVIDER_UNREACHABLE",
        details={"provider": provider},
    )


class AIProvider(ABC):
    """Abstract contract for pluggable LLM providers across BARBARIK AI modules."""

    provider_name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when required credentials or endpoints are present."""

    @abstractmethod
    def default_model(self) -> str:
        """Return the default model identifier for this provider."""

    @abstractmethod
    def setup_hint(self) -> str:
        """Human-readable instructions to configure this provider via environment variables."""

    @abstractmethod
    async def generate(self, request: AIRequest) -> AIResponse:
        """Execute a real completion request against the configured LLM backend."""

    def supports_tools(self) -> bool:
        """Return True if this provider supports native multi-turn tool calling."""
        return False

    async def generate_with_tools(self, request: AIRequest) -> AIResponse:
        """Execute a completion with optional tool declarations and canonical tool_messages."""
        return await self.generate(request)

    async def stream(self, request: AIRequest) -> AsyncIterator[AIStreamChunk]:
        """Stream response tokens when supported; defaults to single-chunk completion."""
        result = await self.generate(request)
        if result.content:
            yield AIStreamChunk(delta=result.content, done=False, provider=result.provider, model=result.model)
        yield AIStreamChunk(
            delta="",
            done=True,
            provider=result.provider,
            model=result.model,
            usage=result.usage,
        )
