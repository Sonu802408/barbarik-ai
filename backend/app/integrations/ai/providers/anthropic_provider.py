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


class AnthropicProvider(AIProvider):
    provider_name = "anthropic"

    def __init__(self, api_key: str, model: str = "") -> None:
        self._api_key = api_key.strip()
        self._model = model.strip() or "claude-3-5-sonnet-latest"

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def default_model(self) -> str:
        return self._model

    def setup_hint(self) -> str:
        return "Set AI_PROVIDER=anthropic, ANTHROPIC_API_KEY, and optionally AI_MODEL in backend/.env."

    def supports_tools(self) -> bool:
        return True

    def _build_payload(self, request: AIRequest, stream: bool = False) -> dict:
        formatted_messages: list[dict] = []
        if request.tool_messages:
            for msg in request.tool_messages:
                role = msg.get("role")
                if role == "user":
                    formatted_messages.append({"role": "user", "content": msg.get("content", "")})
                elif role == "assistant":
                    blocks: list[dict] = []
                    if msg.get("content"):
                        blocks.append({"type": "text", "text": msg["content"]})
                    for tc in msg.get("tool_calls") or []:
                        blocks.append(
                            {
                                "type": "tool_use",
                                "id": tc["id"],
                                "name": tc["name"],
                                "input": tc.get("arguments") or {},
                            }
                        )
                    if blocks:
                        formatted_messages.append({"role": "assistant", "content": blocks})
                elif role == "tool":
                    tr_block = {
                        "type": "tool_result",
                        "tool_use_id": msg.get("tool_call_id", ""),
                        "content": str(msg.get("content", "")),
                    }
                    if formatted_messages and formatted_messages[-1]["role"] == "user" and isinstance(formatted_messages[-1]["content"], list):
                        formatted_messages[-1]["content"].append(tr_block)
                    else:
                        formatted_messages.append({"role": "user", "content": [tr_block]})
        else:
            resolved = request.resolved_messages()
            for idx, msg in enumerate(resolved):
                is_last_user = idx == len(resolved) - 1 and msg["role"] == "user"
                if is_last_user and request.attachments:
                    blocks = []
                    for att in request.attachments:
                        mime = att.get("mime_type", "")
                        b64 = att.get("base64_data", "")
                        if mime.startswith("image/") and b64:
                            blocks.append(
                                {
                                    "type": "image",
                                    "source": {"type": "base64", "media_type": mime, "data": b64},
                                }
                            )
                    blocks.append({"type": "text", "text": msg["content"]})
                    formatted_messages.append({"role": "user", "content": blocks})
                else:
                    formatted_messages.append(msg)

        payload: dict = {
            "model": self._model,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "messages": formatted_messages,
            "stream": stream,
        }
        if request.system_prompt:
            payload["system"] = request.system_prompt
        if request.tools:
            payload["tools"] = [
                {
                    "name": t["name"],
                    "description": t["description"],
                    "input_schema": t["parameters"],
                }
                for t in request.tools
            ]
        return payload

    async def generate_with_tools(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Anthropic provider selected but ANTHROPIC_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        try:
            async with httpx.AsyncClient(timeout=request.timeout_seconds) as client:
                response = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": self._api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json=self._build_payload(request, stream=False),
                )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc

        if response.status_code >= 400:
            raise_provider_http_error(self.provider_name, response.status_code, response.text)

        try:
            data = response.json()
            blocks = data["content"]
            text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            tool_calls: List[AIToolCall] = []
            for idx, b in enumerate(blocks):
                if b.get("type") == "tool_use":
                    name = str(b.get("name") or "").strip()
                    inp = b.get("input")
                    if not isinstance(inp, dict):
                        inp = {}
                    if name:
                        tool_calls.append(
                            AIToolCall(
                                id=str(b.get("id") or f"anthropic_tc_{idx}"),
                                name=name,
                                arguments=inp,
                            )
                        )
        except (ValueError, KeyError, TypeError) as exc:
            raise ServiceUnavailableError(
                "Anthropic returned an invalid or unexpected response payload.",
                code="AI_INVALID_RESPONSE",
                details={"provider": self.provider_name},
            ) from exc

        return AIResponse(
            provider=self.provider_name,
            model=data.get("model", self._model),
            content=text,
            usage=data.get("usage", {}),
            tool_calls=tool_calls,
        )

    async def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Anthropic provider selected but ANTHROPIC_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        try:
            async with httpx.AsyncClient(timeout=request.timeout_seconds) as client:
                response = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": self._api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json=self._build_payload(request, stream=False),
                )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc

        if response.status_code >= 400:
            raise_provider_http_error(self.provider_name, response.status_code, response.text)

        try:
            data = response.json()
            blocks = data["content"]
            text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        except (ValueError, KeyError, TypeError) as exc:
            raise ServiceUnavailableError(
                "Anthropic returned an invalid or unexpected response payload.",
                code="AI_INVALID_RESPONSE",
                details={"provider": self.provider_name},
            ) from exc

        return AIResponse(
            provider=self.provider_name,
            model=data.get("model", self._model),
            content=text,
            usage=data.get("usage", {}),
        )

    async def stream(self, request: AIRequest) -> AsyncIterator[AIStreamChunk]:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Anthropic provider selected but ANTHROPIC_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        try:
            async with httpx.AsyncClient(timeout=request.timeout_seconds) as client:
                async with client.stream(
                    "POST",
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": self._api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json=self._build_payload(request, stream=True),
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
                        if not line.startswith("data: "):
                            continue
                        try:
                            event = json.loads(line[6:].strip())
                        except ValueError:
                            continue
                        etype = event.get("type")
                        if etype == "message_start":
                            resolved_model = event.get("message", {}).get("model", resolved_model)
                        elif etype == "content_block_delta":
                            delta = event.get("delta", {}).get("text") or ""
                            if delta:
                                yield AIStreamChunk(
                                    delta=delta,
                                    done=False,
                                    provider=self.provider_name,
                                    model=resolved_model,
                                )
                        elif etype == "message_stop":
                            break

                    yield AIStreamChunk(
                        delta="",
                        done=True,
                        provider=self.provider_name,
                        model=resolved_model,
                    )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc
