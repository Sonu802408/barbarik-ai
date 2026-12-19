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


class OpenAIProvider(AIProvider):
    provider_name = "openai"

    def __init__(self, api_key: str, model: str = "") -> None:
        self._api_key = api_key.strip()
        self._model = model.strip() or "gpt-4o-mini"

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def default_model(self) -> str:
        return self._model

    def setup_hint(self) -> str:
        return "Set AI_PROVIDER=openai, OPENAI_API_KEY, and optionally AI_MODEL in backend/.env."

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
                                "id": tc["id"],
                                "type": "function",
                                "function": {
                                    "name": tc["name"],
                                    "arguments": json.dumps(tc.get("arguments") or {}),
                                },
                            }
                            for tc in msg["tool_calls"]
                        ]
                    messages.append(entry)
                elif role == "tool":
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": msg.get("tool_call_id", ""),
                            "content": str(msg.get("content", "")),
                        }
                    )
            return messages

        resolved = request.resolved_messages()
        for idx, msg in enumerate(resolved):
            is_last_user = idx == len(resolved) - 1 and msg["role"] == "user"
            if is_last_user and request.attachments:
                parts: list[dict] = [{"type": "text", "text": msg["content"]}]
                for att in request.attachments:
                    mime = att.get("mime_type", "")
                    b64 = att.get("base64_data", "")
                    if mime.startswith("image/") and b64:
                        parts.append(
                            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}
                        )
                messages.append({"role": "user", "content": parts})
            else:
                messages.append(msg)
        return messages

    async def generate_with_tools(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "OpenAI provider selected but OPENAI_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        payload: dict = {
            "model": self._model,
            "messages": self._build_messages(request),
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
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
            async with httpx.AsyncClient(timeout=request.timeout_seconds) as client:
                response = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc

        if response.status_code >= 400:
            raise_provider_http_error(self.provider_name, response.status_code, response.text)

        try:
            data = response.json()
            message = data["choices"][0]["message"]
            content = message.get("content") or ""
            raw_tcs = message.get("tool_calls") or []
            tool_calls: List[AIToolCall] = []
            for idx, tc in enumerate(raw_tcs):
                fn = tc.get("function") or {}
                name = str(fn.get("name") or "").strip()
                raw_args = fn.get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except ValueError:
                    args = {}
                if name:
                    tool_calls.append(
                        AIToolCall(id=str(tc.get("id") or f"openai_tc_{idx}"), name=name, arguments=args)
                    )
            if not content and not tool_calls:
                raise KeyError("choices[0].message.content")
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ServiceUnavailableError(
                "OpenAI returned an invalid or unexpected response payload.",
                code="AI_INVALID_RESPONSE",
                details={"provider": self.provider_name},
            ) from exc

        return AIResponse(
            provider=self.provider_name,
            model=data.get("model", self._model),
            content=content,
            usage=data.get("usage", {}),
            tool_calls=tool_calls,
        )

    async def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "OpenAI provider selected but OPENAI_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        try:
            async with httpx.AsyncClient(timeout=request.timeout_seconds) as client:
                response = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": self._model,
                        "messages": self._build_messages(request),
                        "temperature": request.temperature,
                        "max_tokens": request.max_tokens,
                    },
                )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc

        if response.status_code >= 400:
            raise_provider_http_error(self.provider_name, response.status_code, response.text)

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise KeyError("choices[0].message.content")
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ServiceUnavailableError(
                "OpenAI returned an invalid or unexpected response payload.",
                code="AI_INVALID_RESPONSE",
                details={"provider": self.provider_name},
            ) from exc

        return AIResponse(
            provider=self.provider_name,
            model=data.get("model", self._model),
            content=content,
            usage=data.get("usage", {}),
        )

    async def stream(self, request: AIRequest) -> AsyncIterator[AIStreamChunk]:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "OpenAI provider selected but OPENAI_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        try:
            async with httpx.AsyncClient(timeout=request.timeout_seconds) as client:
                async with client.stream(
                    "POST",
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": self._model,
                        "messages": self._build_messages(request),
                        "temperature": request.temperature,
                        "max_tokens": request.max_tokens,
                        "stream": True,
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
                    async for line in response.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        payload = line[6:].strip()
                        if payload == "[DONE]":
                            break
                        try:
                            chunk = json.loads(payload)
                        except ValueError:
                            continue
                        resolved_model = chunk.get("model", resolved_model)
                        choices = chunk.get("choices") or []
                        if choices:
                            delta = choices[0].get("delta", {}).get("content") or ""
                            if delta:
                                yield AIStreamChunk(
                                    delta=delta,
                                    done=False,
                                    provider=self.provider_name,
                                    model=resolved_model,
                                )

                    yield AIStreamChunk(
                        delta="",
                        done=True,
                        provider=self.provider_name,
                        model=resolved_model,
                    )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc
