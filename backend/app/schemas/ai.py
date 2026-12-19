from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class AIProviderStatusOut(BaseModel):
    active_provider: str
    configured: bool
    model: Optional[str] = None
    available_providers: List[str]
    setup_hint: str


class AIProviderConfigUpdateRequest(BaseModel):
    provider: Literal["none", "jarvis", "openai", "anthropic", "gemini", "ollama"]
    model: Optional[str] = Field(default=None, max_length=120)
    api_key: Optional[str] = Field(default=None, max_length=512)
    ollama_base_url: Optional[str] = Field(default=None, max_length=255)


class AIGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=16000)
    system_prompt: Optional[str] = Field(default=None, max_length=4000)
    project_id: Optional[str] = None
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=64, le=8192)


class AIGenerateResponse(BaseModel):
    provider: str
    model: str
    content: str
    usage: Dict[str, Any] = {}
