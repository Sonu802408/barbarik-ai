import os
from pathlib import Path
from typing import Dict

from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, get_settings
from app.core.exceptions import ValidationError
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import SUPPORTED_PROVIDERS, get_ai_provider
from app.models.user import User
from app.schemas.ai import (
    AIGenerateRequest,
    AIGenerateResponse,
    AIProviderConfigUpdateRequest,
    AIProviderStatusOut,
)
from app.services.project_service import ProjectService

_PROVIDER_KEY_ENV: Dict[str, str] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
}

_PROVIDER_DEFAULT_MODELS: Dict[str, str] = {
    "jarvis": "barbarik-jarvis-v1",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-sonnet-latest",
    "gemini": "gemini-2.5-flash",
    "ollama": "llama3.1",
    "none": "",
}


def _upsert_env_file(env_path: Path, updates: Dict[str, str]) -> None:
    """Update or append key=value pairs in a .env file while preserving unrelated entries."""
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    seen: set[str] = set()
    new_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key, _ = line.split("=", 1)
        clean_key = key.strip()
        if clean_key in updates:
            new_lines.append(f"{clean_key}={updates[clean_key]}")
            seen.add(clean_key)
        else:
            new_lines.append(line)

    for key, value in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={value}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


class AIService:
    @staticmethod
    def get_status() -> AIProviderStatusOut:
        provider = get_ai_provider()
        return AIProviderStatusOut(
            active_provider=provider.provider_name,
            configured=provider.is_configured(),
            model=provider.default_model() or None,
            available_providers=SUPPORTED_PROVIDERS,
            setup_hint=provider.setup_hint(),
        )

    @staticmethod
    def update_config(payload: AIProviderConfigUpdateRequest) -> AIProviderStatusOut:
        settings = get_settings()
        provider_name = payload.provider.strip().lower()
        model_name = (payload.model or "").strip() or _PROVIDER_DEFAULT_MODELS.get(provider_name, "")

        updates: Dict[str, str] = {
            "AI_PROVIDER": provider_name,
            "AI_MODEL": model_name,
        }

        if provider_name in _PROVIDER_KEY_ENV:
            env_key = _PROVIDER_KEY_ENV[provider_name]
            supplied_key = (payload.api_key or "").strip()
            existing_key = str(getattr(settings, env_key, "") or "").strip()
            resolved_key = supplied_key or existing_key
            if not resolved_key:
                raise ValidationError(
                    f"An API key ({env_key}) is required to activate '{provider_name}'."
                )
            if supplied_key:
                updates[env_key] = supplied_key
        elif provider_name == "ollama":
            base_url = (payload.ollama_base_url or "").strip() or settings.OLLAMA_BASE_URL
            if not base_url:
                raise ValidationError("OLLAMA_BASE_URL is required for Ollama.")
            updates["OLLAMA_BASE_URL"] = base_url

        for key, value in updates.items():
            os.environ[key] = value

        if settings.APP_ENV.strip().lower() != "test":
            _upsert_env_file(BASE_DIR / ".env", updates)

        get_settings.cache_clear()
        return AIService.get_status()

    @staticmethod
    async def generate(
        db: Session,
        user: User,
        payload: AIGenerateRequest,
    ) -> AIGenerateResponse:
        provider = get_ai_provider()
        system_prompt = payload.system_prompt or (
            "You are BARBARIK AI, a universal hardware & gadget engineering assistant. "
            "Provide concise, accurate engineering analysis."
        )

        if payload.project_id:
            project = ProjectService.get_owned_project(db, payload.project_id, user)
            system_prompt += (
                f"\nActive Project Context: Name='{project.name}', "
                f"Category='{project.category}', Status='{project.status}', "
                f"Description='{project.description[:1200]}'."
            )

        result = await provider.generate(
            AIRequest(
                prompt=payload.prompt,
                system_prompt=system_prompt,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
            )
        )

        if payload.project_id:
            ProjectService._record_history(
                db=db,
                project_id=payload.project_id,
                actor_id=user.id,
                event_type="ai_prompt_executed",
                module_name="ai_brain",
                summary=f"Executed AI prompt via '{result.provider}' ({result.model}).",
                payload={"provider": result.provider, "model": result.model},
            )
            db.commit()

        return AIGenerateResponse(
            provider=result.provider,
            model=result.model,
            content=result.content,
            usage=result.usage,
        )
