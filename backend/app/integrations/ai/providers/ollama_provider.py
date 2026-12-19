import json
from typing import AsyncIterator, List

import httpx

from app.core.exceptions import ServiceUnavailableError
from app.integrations.ai.base import (
    AIProvider,
    AIRequest,
    AIResponse,
    AIStreamChunk,
    AIToolCall,
    raise_provider_http_error,
    translate_transport_error,
)


class OllamaProvider(AIProvider):
    provider_name = "ollama"

    def __init__(self, base_url: str, model: str = "") -> None:
        self._base_url = base_url.strip().rstrip("/")
        self._model = model.strip() or "llama3.1"

    def is_configured(self) -> bool:
        return bool(self._base_url)

    def default_model(self) -> str:
        return self._model

    def setup_hint(self) -> str:
        return "Run Ollama locally and set AI_PROVIDER=ollama, OLLAMA_BASE_URL, and AI_MODEL in backend/.env."

    def supports_tools(self) -> bool:
        return True

    def _build_messages(self, request: AIRequest) -> list[dict]:
        messages: list[dict] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        if request.tool_messages:
            for msg in request.tool_messages:
                role = msg.get("role")
                if role == "user":
                    messages.append({"role": "user", "content": msg.get("content", "")})
                elif role == "assistant":
                    entry: dict = {"role": "assistant", "content": msg.get("content") or ""}
                    if msg.get("tool_calls"):
                        entry["tool_calls"] = [
                            {
                                "function": {
                                    "name": tc["name"],
                                    "arguments": tc.get("arguments") or {},
                                }
                            }
                            for tc in msg["tool_calls"]
                        ]
                    messages.append(entry)
                elif role == "tool":
                    messages.append({"role": "tool", "content": str(msg.get("content", ""))})
            return messages

        resolved = request.resolved_messages()
        for idx, msg in enumerate(resolved):
            is_last_user = idx == len(resolved) - 1 and msg["role"] == "user"
            if is_last_user and request.attachments:
                images = [
                    att["base64_data"]
                    for att in request.attachments
                    if att.get("mime_type", "").startswith("image/") and att.get("base64_data")
                ]
                entry = {"role": "user", "content": msg["content"]}
                if images:
                    entry["images"] = images
                messages.append(entry)
            else:
                messages.append(msg)
        return messages

    async def generate_with_tools(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Ollama provider selected but OLLAMA_BASE_URL is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        payload: dict = {
            "model": self._model,
            "messages": self._build_messages(request),
            "stream": False,
            "options": {"temperature": request.temperature},
        }
        if request.tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["parameters"],
                    },
                }
                for t in request.tools
            ]

        try:
            async with httpx.AsyncClient(timeout=max(request.timeout_seconds, 120.0)) as client:
                response = await client.post(
                    f"{self._base_url}/api/chat",
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc

        if response.status_code >= 400:
            raise_provider_http_error(self.provider_name, response.status_code, response.text)

        try:
            data = response.json()
            msg = data["message"]
            content = msg.get("content") or ""
            raw_tcs = msg.get("tool_calls") or []
            tool_calls: List[AIToolCall] = []
            for idx, tc in enumerate(raw_tcs):
                fn = tc.get("function") or {}
                name = str(fn.get("name") or "").strip()
                args = fn.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                if name:
                    tool_calls.append(AIToolCall(id=f"ollama_tc_{idx}_{name}", name=name, arguments=args))
            if not content and not tool_calls:
                raise KeyError("message.content")
        except (ValueError, KeyError, TypeError) as exc:
            raise ServiceUnavailableError(
                "Ollama returned an invalid or unexpected response payload.",
                code="AI_INVALID_RESPONSE",
                details={"provider": self.provider_name},
            ) from exc

        return AIResponse(
            provider=self.provider_name,
            model=data.get("model", self._model),
            content=content,
            usage={
                "prompt_eval_count": data.get("prompt_eval_count"),
                "eval_count": data.get("eval_count"),
            },
            tool_calls=tool_calls,
        )

    async def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Ollama provider selected but OLLAMA_BASE_URL is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        try:
            async with httpx.AsyncClient(timeout=max(request.timeout_seconds, 120.0)) as client:
                response = await client.post(
                    f"{self._base_url}/api/chat",
                    json={
                        "model": self._model,
                        "messages": self._build_messages(request),
                        "stream": False,
                        "options": {"temperature": request.temperature},
                    },
                )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc

        if response.status_code >= 400:
            raise_provider_http_error(self.provider_name, response.status_code, response.text)

        try:
            data = response.json()
            content = data["message"]["content"]
            if not isinstance(content, str):
                raise KeyError("message.content")
        except (ValueError, KeyError, TypeError) as exc:
            raise ServiceUnavailableError(
                "Ollama returned an invalid or unexpected response payload.",
                code="AI_INVALID_RESPONSE",
                details={"provider": self.provider_name},
            ) from exc

        return AIResponse(
            provider=self.provider_name,
            model=data.get("model", self._model),
            content=content,
            usage={
                "prompt_eval_count": data.get("prompt_eval_count"),
                "eval_count": data.get("eval_count"),
            },
        )

    async def stream(self, request: AIRequest) -> AsyncIterator[AIStreamChunk]:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Ollama provider selected but OLLAMA_BASE_URL is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        try:
            async with httpx.AsyncClient(timeout=max(request.timeout_seconds, 120.0)) as client:
                async with client.stream(
                    "POST",
                    f"{self._base_url}/api/chat",
                    json={
                        "model": self._model,
                        "messages": self._build_messages(request),
                        "stream": True,
                        "options": {"temperature": request.temperature},
                    },
                ) as response:
                    if response.status_code >= 400:
                        body = await response.aread()
                        raise_provider_http_error(
                            self.provider_name,
                            response.status_code,
                            body.decode("utf-8", errors="ignore"),
                        )

                    resolved_model = self._model
                    usage: dict = {}
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        try:
                            chunk = json.loads(line)
                        except ValueError:
                            continue
                        resolved_model = chunk.get("model", resolved_model)
                        delta = chunk.get("message", {}).get("content") or ""
                        if delta:
                            yield AIStreamChunk(
                                delta=delta,
                                done=False,
                                provider=self.provider_name,
                                model=resolved_model,
                            )
                        if chunk.get("done"):
                            usage = {
                                "prompt_eval_count": chunk.get("prompt_eval_count"),
                                "eval_count": chunk.get("eval_count"),
                            }
                            break

                    yield AIStreamChunk(
                        delta="",
                        done=True,
                        provider=self.provider_name,
                        model=resolved_model,
                        usage=usage,
                    )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc
