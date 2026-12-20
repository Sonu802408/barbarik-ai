import asyncio
import json
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List

import httpx

_ORIGINAL_ASYNC_CLIENT = httpx.AsyncClient
_LOOP_CLIENTS: Dict[int, httpx.AsyncClient] = {}


@asynccontextmanager
async def _gemini_http_client(timeout_seconds: float):
    if httpx.AsyncClient is not _ORIGINAL_ASYNC_CLIENT:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            yield client
        return

    loop_id = id(asyncio.get_running_loop())
    client = _LOOP_CLIENTS.get(loop_id)
    if client is None or client.is_closed:
        client = _ORIGINAL_ASYNC_CLIENT(
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            timeout=timeout_seconds,
        )
        _LOOP_CLIENTS[loop_id] = client
    else:
        client.timeout = httpx.Timeout(timeout_seconds)
    yield client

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


class GeminiProvider(AIProvider):
    provider_name = "gemini"

    def __init__(self, api_key: str, model: str = "") -> None:
        self._api_key = api_key.strip()
        cleaned_model = model.strip()
        if cleaned_model.startswith("models/"):
            cleaned_model = cleaned_model[len("models/") :]
        self._model = cleaned_model or "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def default_model(self) -> str:
        return self._model

    def setup_hint(self) -> str:
        return "Set AI_PROVIDER=gemini, GEMINI_API_KEY, and optionally AI_MODEL in backend/.env."

    def supports_tools(self) -> bool:
        return True

    def _build_payload(self, request: AIRequest) -> dict:
        contents: list[dict] = []
        if request.tool_messages:
            for msg in request.tool_messages:
                role = msg.get("role")
                if role == "user":
                    text = msg.get("content", "")
                    if contents and contents[-1]["role"] == "user":
                        contents[-1]["parts"].append({"text": text})
                    else:
                        contents.append({"role": "user", "parts": [{"text": text}]})
                elif role == "assistant":
                    raw_parts = msg.get("raw")
                    if isinstance(raw_parts, list) and raw_parts:
                        parts = raw_parts
                    else:
                        parts = []
                        if msg.get("content"):
                            parts.append({"text": msg["content"]})
                        for tc in msg.get("tool_calls") or []:
                            parts.append(
                                {
                                    "functionCall": {
                                        "name": tc["name"],
                                        "args": tc.get("arguments") or {},
                                    }
                                }
                            )
                    if parts:
                        contents.append({"role": "model", "parts": parts})
                elif role == "tool":
                    fr_part = {
                        "functionResponse": {
                            "name": msg.get("name", "tool"),
                            "response": {"result": msg.get("content", "")},
                        }
                    }
                    if contents and contents[-1]["role"] == "user":
                        contents[-1]["parts"].append(fr_part)
                    else:
                        contents.append({"role": "user", "parts": [fr_part]})
        else:
            for msg in request.resolved_messages():
                role = "model" if msg["role"] == "assistant" else "user"
                if contents and contents[-1]["role"] == role:
                    contents[-1]["parts"].append({"text": msg["content"]})
                else:
                    contents.append({"role": role, "parts": [{"text": msg["content"]}]})

        if request.attachments and contents:
            last_user = next((c for c in reversed(contents) if c["role"] == "user"), contents[-1])
            for att in request.attachments:
                mime = att.get("mime_type", "")
                b64 = att.get("base64_data", "")
                if mime.startswith("image/") and b64:
                    last_user["parts"].append({"inlineData": {"mimeType": mime, "data": b64}})

        payload: dict = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_tokens,
            },
        }
        if request.system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": request.system_prompt}]}
        if request.tools:
            payload["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t["name"],
                            "description": t["description"],
                            "parameters": t["parameters"],
                        }
                        for t in request.tools
                    ]
                }
            ]
        return payload

    @staticmethod
    def _extract_text_from_parts(parts: list[dict]) -> str:
        non_thought = "".join(
            p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p and not p.get("thought")
        )
        if non_thought.strip():
            return non_thought
        return "".join(
            p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p
        )

    @staticmethod
    def _extract_tool_calls_from_parts(parts: list[dict]) -> List[AIToolCall]:
        calls: List[AIToolCall] = []
        for idx, p in enumerate(parts):
            if not isinstance(p, dict) or "functionCall" not in p:
                continue
            fc = p.get("functionCall") or {}
            name = str(fc.get("name") or "").strip()
            args = fc.get("args")
            if not isinstance(args, dict):
                args = {}
            if name:
                calls.append(AIToolCall(id=f"gemini_tc_{idx}_{name}", name=name, arguments=args))
        return calls

    async def generate_with_tools(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Gemini provider selected but GEMINI_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        payload = self._build_payload(request)
        response: httpx.Response | None = None
        last_exc: Exception | None = None
        attempt_timeout = min(float(request.timeout_seconds or 30.0), 28.0)

        for attempt in range(3):
            try:
                async with _gemini_http_client(attempt_timeout) as client:
                    response = await client.post(
                        url,
                        headers={"x-goog-api-key": self._api_key},
                        json=payload,
                    )
                if response.status_code in (429, 502, 503, 504) and attempt < 2:
                    await asyncio.sleep(0.45 * (attempt + 1))
                    continue
                break
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < 2:
                    await asyncio.sleep(0.45 * (attempt + 1))
                    continue
                raise translate_transport_error(self.provider_name, exc) from exc

        if response is None:
            raise translate_transport_error(
                self.provider_name, last_exc or httpx.ConnectError("No response from Gemini")
            )

        if response.status_code >= 400:
            raise_provider_http_error(self.provider_name, response.status_code, response.text)

        try:
            data = response.json()
            if "error" in data and isinstance(data["error"], dict):
                err_code = int(data["error"].get("code") or 502)
                raise_provider_http_error(self.provider_name, err_code, json.dumps(data["error"]))
            candidates = data.get("candidates") or []
            if not candidates:
                block_reason = (data.get("promptFeedback") or {}).get("blockReason")
                if block_reason:
                    raise ServiceUnavailableError(
                        f"Gemini blocked the prompt ({block_reason}). Rephrase and retry.",
                        code="AI_CONTENT_BLOCKED",
                        details={"provider": self.provider_name, "block_reason": block_reason},
                    )
                raise KeyError("candidates")
            content_obj = candidates[0].get("content") or {}
            parts = content_obj.get("parts") or []
            text = self._extract_text_from_parts(parts)
            tool_calls = self._extract_tool_calls_from_parts(parts)
            if not text.strip() and not tool_calls:
                finish_reason = str(candidates[0].get("finishReason") or "")
                if finish_reason:
                    text = "Done."
                else:
                    raise KeyError("candidates[0].content.parts")
        except ServiceUnavailableError:
            raise
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ServiceUnavailableError(
                "Gemini returned an invalid or unexpected response payload.",
                code="AI_INVALID_RESPONSE",
                details={"provider": self.provider_name},
            ) from exc

        return AIResponse(
            provider=self.provider_name,
            model=self._model,
            content=text,
            usage=data.get("usageMetadata", {}),
            tool_calls=tool_calls,
            raw_assistant_message=parts,
        )

    async def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Gemini provider selected but GEMINI_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        payload = self._build_payload(request)
        response: httpx.Response | None = None
        last_exc: Exception | None = None

        for attempt in range(3):
            try:
                async with _gemini_http_client(request.timeout_seconds) as client:
                    response = await client.post(
                        url,
                        headers={"x-goog-api-key": self._api_key},
                        json=payload,
                    )
                if response.status_code in (429, 502, 503, 504) and attempt < 2:
                    await asyncio.sleep(0.7 * (attempt + 1))
                    continue
                break
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < 2:
                    await asyncio.sleep(0.7 * (attempt + 1))
                    continue
                raise translate_transport_error(self.provider_name, exc) from exc

        if response is None:
            raise translate_transport_error(
                self.provider_name, last_exc or httpx.ConnectError("No response from Gemini")
            )

        if response.status_code >= 400:
            raise_provider_http_error(self.provider_name, response.status_code, response.text)

        try:
            data = response.json()
            if "error" in data and isinstance(data["error"], dict):
                err_code = int(data["error"].get("code") or 502)
                raise_provider_http_error(self.provider_name, err_code, json.dumps(data["error"]))
            candidates = data.get("candidates") or []
            if not candidates:
                block_reason = (data.get("promptFeedback") or {}).get("blockReason")
                if block_reason:
                    raise ServiceUnavailableError(
                        f"Gemini blocked the prompt ({block_reason}). Rephrase and retry.",
                        code="AI_CONTENT_BLOCKED",
                        details={"provider": self.provider_name, "block_reason": block_reason},
                    )
                raise KeyError("candidates")
            parts = candidates[0]["content"]["parts"]
            text = self._extract_text_from_parts(parts)
            if not text.strip():
                raise KeyError("candidates[0].content.parts")
        except ServiceUnavailableError:
            raise
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ServiceUnavailableError(
                "Gemini returned an invalid or unexpected response payload.",
                code="AI_INVALID_RESPONSE",
                details={"provider": self.provider_name},
            ) from exc

        return AIResponse(
            provider=self.provider_name,
            model=self._model,
            content=text,
            usage=data.get("usageMetadata", {}),
        )

    async def stream(self, request: AIRequest) -> AsyncIterator[AIStreamChunk]:
        if not self.is_configured():
            raise ServiceUnavailableError(
                "Gemini provider selected but GEMINI_API_KEY is not configured.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": self.provider_name, "hint": self.setup_hint()},
            )

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:streamGenerateContent?alt=sse"
        try:
            async with _gemini_http_client(request.timeout_seconds) as client:
                async with client.stream(
                    "POST",
                    url,
                    headers={"x-goog-api-key": self._api_key},
                    json=self._build_payload(request),
                ) as response:
                    if response.status_code >= 400:
                        body = await response.aread()
                        raise_provider_http_error(
                            self.provider_name,
                            response.status_code,
                            body.decode("utf-8", errors="ignore"),
                        )

                    usage: dict = {}
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        try:
                            chunk = json.loads(line[6:].strip())
                        except ValueError:
                            continue
                        if "error" in chunk and isinstance(chunk["error"], dict):
                            err_code = int(chunk["error"].get("code") or 502)
                            raise_provider_http_error(self.provider_name, err_code, json.dumps(chunk["error"]))
                        if "usageMetadata" in chunk:
                            usage = chunk["usageMetadata"]
                        candidates = chunk.get("candidates") or []
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            delta = self._extract_text_from_parts(parts)
                            if delta:
                                yield AIStreamChunk(
                                    delta=delta,
                                    done=False,
                                    provider=self.provider_name,
                                    model=self._model,
                                )

                    yield AIStreamChunk(
                        delta="",
                        done=True,
                        provider=self.provider_name,
                        model=self._model,
                        usage=usage,
                    )
        except httpx.HTTPError as exc:
            raise translate_transport_error(self.provider_name, exc) from exc
