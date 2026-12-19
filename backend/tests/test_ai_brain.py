import json
import os
from typing import Any, Dict, List

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


def _register_headers(client: TestClient, email: str = "brain@barbarik.ai") -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "AI Brain Engineer",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _create_project(client: TestClient, headers: dict, name: str, description: str) -> str:
    resp = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "name": name,
            "description": description,
            "category": "wearables",
            "status": "architecture",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


class _FakeStreamResponse:
    def __init__(self, status_code: int, lines: List[str], body: bytes = b"") -> None:
        self.status_code = status_code
        self._lines = lines
        self._body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def aread(self) -> bytes:
        return self._body

    async def aiter_lines(self):
        for line in self._lines:
            yield line


def _patch_openai_transport(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    """Intercept httpx.AsyncClient.post/stream at the HTTP client boundary for provider tests."""
    captured: list = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            self.timeout = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers: dict | None = None, json: dict | None = None):
            captured.append({"url": url, "headers": headers, "json": json})
            return handler("post", url, headers or {}, json or {})

        def stream(self, method: str, url: str, headers: dict | None = None, json: dict | None = None):
            captured.append({"url": url, "headers": headers, "json": json})
            return handler("stream", url, headers or {}, json or {})

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    return captured  # type: ignore[return-value]


def test_ai_provider_configuration_and_error_handling(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _register_headers(test_client, "cfg@barbarik.ai")
    conv = test_client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "Provider Test"},
    ).json()

    # 1. Invalid API key (HTTP 401 from upstream)
    os.environ["AI_PROVIDER"] = "openai"
    os.environ["AI_MODEL"] = "gpt-4o-mini"
    os.environ["OPENAI_API_KEY"] = "sk-invalid-test"
    get_settings.cache_clear()

    status_res = test_client.get("/api/v1/ai/status", headers=headers)
    assert status_res.status_code == 200
    assert status_res.json()["active_provider"] == "openai"
    assert status_res.json()["configured"] is True

    _patch_openai_transport(
        monkeypatch,
        lambda m, u, h, j: httpx.Response(401, json={"error": "invalid_api_key"}),
    )
    bad_key_resp = test_client.post(
        f"/api/v1/chat/conversations/{conv['id']}/messages",
        headers=headers,
        json={"content": "Check my power budget"},
    )
    assert bad_key_resp.status_code == 503
    assert bad_key_resp.json()["code"] == "AI_INVALID_API_KEY"

    # 2. Timeout handling
    def _timeout_handler(*args, **kwargs):
        raise httpx.ReadTimeout("timed out")

    _patch_openai_transport(monkeypatch, _timeout_handler)
    timeout_resp = test_client.post(
        f"/api/v1/chat/conversations/{conv['id']}/messages",
        headers=headers,
        json={"content": "Analyze thermal dissipation"},
    )
    assert timeout_resp.status_code == 503
    assert timeout_resp.json()["code"] == "AI_TIMEOUT"

    # 3. Invalid upstream JSON payload handling
    _patch_openai_transport(
        monkeypatch,
        lambda m, u, h, j: httpx.Response(200, json={"unexpected": True}),
    )
    invalid_resp = test_client.post(
        f"/api/v1/chat/conversations/{conv['id']}/messages",
        headers=headers,
        json={"content": "Suggest a BLE MCU"},
    )
    assert invalid_resp.status_code == 503
    assert invalid_resp.json()["code"] == "AI_INVALID_RESPONSE"

    # Reset env
    os.environ["AI_PROVIDER"] = "none"
    os.environ["OPENAI_API_KEY"] = ""
    get_settings.cache_clear()


def test_conversation_lifecycle_and_memory_isolation(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _register_headers(test_client, "iso@barbarik.ai")
    proj_a = _create_project(test_client, headers, "Solar Beacon Alpha", "LoRa solar tracker")
    proj_b = _create_project(test_client, headers, "Acoustic Earbud Beta", "ANC TWS earbuds")

    # Create isolated memories in Project A and Project B
    mem_a = test_client.post(
        f"/api/v1/projects/{proj_a}/memories",
        headers=headers,
        json={
            "memory_type": "design_decision",
            "title": "Use SX1262 LoRa Radio",
            "content": "Selected Semtech SX1262 for 915MHz sub-GHz telemetry.",
            "importance": 5,
            "tags": ["lora", "rf"],
        },
    )
    assert mem_a.status_code == 201
    mem_a_id = mem_a.json()["id"]

    mem_b = test_client.post(
        f"/api/v1/projects/{proj_b}/memories",
        headers=headers,
        json={
            "memory_type": "budget_constraint",
            "title": "Max BOM $18",
            "content": "Target QCC3071 ANC SoC under $18 BOM at 5k units.",
            "importance": 4,
            "tags": ["bom", "audio"],
        },
    )
    assert mem_b.status_code == 201

    # Verify strict isolation in memory list & search
    list_a = test_client.get(f"/api/v1/projects/{proj_a}/memories?search=SX1262", headers=headers)
    assert list_a.status_code == 200 and list_a.json()["total"] == 1
    leak_check = test_client.get(f"/api/v1/projects/{proj_a}/memories?search=QCC3071", headers=headers)
    assert leak_check.status_code == 200 and leak_check.json()["total"] == 0

    # Update & delete memory
    upd_mem = test_client.patch(
        f"/api/v1/projects/{proj_a}/memories/{mem_a_id}",
        headers=headers,
        json={"importance": 4, "title": "Use SX1262 LoRa Transceiver"},
    )
    assert upd_mem.status_code == 200 and upd_mem.json()["title"] == "Use SX1262 LoRa Transceiver"

    # Conversation CRUD bound to Project A
    conv_res = test_client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "RF Architecture", "project_id": proj_a, "expertise_level": "advanced"},
    )
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["id"]

    # Configure OpenAI test key and capture the assembled system prompt
    os.environ["AI_PROVIDER"] = "openai"
    os.environ["OPENAI_API_KEY"] = "sk-test-valid"
    get_settings.cache_clear()

    seen_payloads: list = []

    def _ok_post(m, u, h, j):
        seen_payloads.append(j)
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [{"message": {"content": "Verified SX1262 RF architecture path."}}],
                "usage": {"total_tokens": 42},
            },
        )

    _patch_openai_transport(monkeypatch, _ok_post)

    send_res = test_client.post(
        f"/api/v1/chat/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": "Review my RF link budget", "action_type": "review_design"},
    )
    assert send_res.status_code == 200, send_res.text
    assert send_res.json()["assistant_message"]["content"] == "Verified SX1262 RF architecture path."

    # Verify Project A context & memory were injected and Project B was NEVER leaked
    system_prompt = seen_payloads[-1]["messages"][0]["content"]
    assert "Solar Beacon Alpha" in system_prompt
    assert "SX1262" in system_prompt
    assert "Acoustic Earbud Beta" not in system_prompt
    assert "QCC3071" not in system_prompt

    # Regenerate response
    regen_res = test_client.post(
        f"/api/v1/chat/conversations/{conv_id}/regenerate",
        headers=headers,
    )
    assert regen_res.status_code == 200

    # Rename, search, clear, and delete conversation
    ren = test_client.patch(
        f"/api/v1/chat/conversations/{conv_id}",
        headers=headers,
        json={"title": "SX1262 RF Review"},
    )
    assert ren.status_code == 200 and ren.json()["title"] == "SX1262 RF Review"

    srch = test_client.get(
        f"/api/v1/chat/conversations?project_id={proj_a}&search=SX1262",
        headers=headers,
    )
    assert srch.status_code == 200 and srch.json()["total"] == 1

    clr = test_client.delete(f"/api/v1/chat/conversations/{conv_id}/messages", headers=headers)
    assert clr.status_code == 200 and len(clr.json()["messages"]) == 0

    del_conv = test_client.delete(f"/api/v1/chat/conversations/{conv_id}", headers=headers)
    assert del_conv.status_code == 200

    os.environ["AI_PROVIDER"] = "none"
    os.environ["OPENAI_API_KEY"] = ""
    get_settings.cache_clear()


def test_streaming_and_12_stage_reasoning_pipeline(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _register_headers(test_client, "stream@barbarik.ai")
    proj_id = _create_project(test_client, headers, "Pocket Spectrometer", "Handheld NIR scanner")
    conv_id = test_client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "Spectrometer Brain", "project_id": proj_id},
    ).json()["id"]

    os.environ["AI_PROVIDER"] = "openai"
    os.environ["OPENAI_API_KEY"] = "sk-test-stream"
    get_settings.cache_clear()

    # 1. Test SSE Streaming endpoint
    sse_lines = [
        'data: {"model":"gpt-4o-mini","choices":[{"delta":{"content":"Optical "}}]}',
        'data: {"model":"gpt-4o-mini","choices":[{"delta":{"content":"bench design."}}]}',
        "data: [DONE]",
    ]

    def _stream_handler(m, u, h, j):
        if m == "stream":
            return _FakeStreamResponse(200, sse_lines)
        analysis_json = {
            "idea_understanding": "Compact handheld NIR material scanner.",
            "problem_definition": "Enable field spectroscopy under 150g.",
            "main_objectives": ["Low power", "USB-C recharge"],
            "functional_requirements": ["900-1700nm scan"],
            "technical_requirements": ["InGaAs linear array"],
            "required_engineering_domains": ["Optics", "Electronics", "Firmware"],
            "possible_technologies": ["DLP MEMS", "BLE 5.3"],
            "preliminary_component_categories": ["MCU", "Optical sensor", "PMIC"],
            "feasibility_assessment": "Feasible with MEMS spectrometer module.",
            "risks_and_limitations": ["Thermal drift on InGaAs"],
            "estimated_complexity": "High - optical calibration needed",
            "proposed_development_stages": ["Concept", "Optical bench", "PCB"],
            "follow_up_questions": ["What target wavelength accuracy is needed?"],
            "summary_markdown": "### Spectrometer Analysis\nFeasible handheld architecture.",
        }
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {"message": {"content": f"```json\n{json.dumps(analysis_json)}\n```"}}
                ],
                "usage": {"total_tokens": 120},
            },
        )

    _patch_openai_transport(monkeypatch, _stream_handler)

    stream_resp = test_client.post(
        f"/api/v1/chat/conversations/{conv_id}/stream",
        headers=headers,
        json={"content": "Outline the optical path"},
    )
    assert stream_resp.status_code == 200
    assert "event: token" in stream_resp.text
    assert "event: done" in stream_resp.text
    assert "Optical bench design." in stream_resp.text

    # 2. Test 12-stage Engineering Reasoning Pipeline
    analyze_resp = test_client.post(
        f"/api/v1/chat/conversations/{conv_id}/analyze",
        headers=headers,
        json={"idea_prompt": "Build a handheld NIR pocket spectrometer under 150g."},
    )
    assert analyze_resp.status_code == 200, analyze_resp.text
    assistant_msg = analyze_resp.json()["assistant_message"]
    assert assistant_msg["action_type"] == "structured_analysis"
    assert assistant_msg["analysis_json"]["estimated_complexity"].startswith("High")

    # Confirm project specifications_json persisted the 12-stage output
    proj_detail = test_client.get(f"/api/v1/projects/{proj_id}", headers=headers).json()
    assert "ai_brain_12_stage" in proj_detail["specifications_json"]

    # Confirm conversation history contains all 4 messages in order
    conv_detail = test_client.get(f"/api/v1/chat/conversations/{conv_id}", headers=headers).json()
    assert len(conv_detail["messages"]) == 4

    os.environ["AI_PROVIDER"] = "none"
    os.environ["OPENAI_API_KEY"] = ""
    get_settings.cache_clear()


def test_rate_limit_multi_provider_extract_and_user_isolation(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers_a = _register_headers(test_client, "owner_a@barbarik.ai")
    headers_b = _register_headers(test_client, "owner_b@barbarik.ai")
    proj_id = _create_project(test_client, headers_a, "Robotic Gripper", "6-DOF tactile robotic gripper")

    # 1. Verify Gemini, Anthropic, and Ollama provider selection & config status
    try:
        os.environ["AI_PROVIDER"] = "gemini"
        os.environ["AI_MODEL"] = "gemini-2.5-flash"
        os.environ["GEMINI_API_KEY"] = "AIza-test-key"
        get_settings.cache_clear()
        st = test_client.get("/api/v1/ai/status", headers=headers_a).json()
        assert st["active_provider"] == "gemini"
        assert st["configured"] is True
        assert st["model"] == "gemini-2.5-flash"

        # Rate-limit / quota handling (HTTP 429 -> 503 AI_RATE_LIMITED)
        _patch_openai_transport(
            monkeypatch,
            lambda m, u, h, j: httpx.Response(429, json={"error": "rate_limit"}),
        )
        rate_resp = test_client.post(
            "/api/v1/ai/generate",
            headers=headers_a,
            json={"prompt": "Compute gripper torque budget", "project_id": proj_id},
        )
        assert rate_resp.status_code == 503
        assert rate_resp.json()["code"] == "AI_RATE_LIMITED"

        # Gemini invalid API key (HTTP 400 API_KEY_INVALID -> 503 AI_INVALID_API_KEY)
        _patch_openai_transport(
            monkeypatch,
            lambda m, u, h, j: httpx.Response(
                400,
                json={"error": {"code": 400, "message": "API key not valid.", "status": "INVALID_ARGUMENT"}},
            ),
        )
        bad_gemini_key = test_client.post(
            "/api/v1/ai/generate",
            headers=headers_a,
            json={"prompt": "Compute gripper torque budget", "project_id": proj_id},
        )
        assert bad_gemini_key.status_code == 503
        assert bad_gemini_key.json()["code"] == "AI_INVALID_API_KEY"

        # Successful /api/v1/ai/generate via Gemini response format (ignoring thought parts)
        _patch_openai_transport(
            monkeypatch,
            lambda m, u, h, j: httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": "internal reasoning", "thought": True},
                                    {"text": "Required stall torque: 1.8 N*m."},
                                ]
                            }
                        }
                    ],
                    "usageMetadata": {"totalTokenCount": 55},
                },
            ),
        )
        gen_ok = test_client.post(
            "/api/v1/ai/generate",
            headers=headers_a,
            json={"prompt": "Compute gripper torque budget", "project_id": proj_id},
        )
        assert gen_ok.status_code == 200, gen_ok.text
        assert gen_ok.json()["content"] == "Required stall torque: 1.8 N*m."

        # Gemini SSE streaming
        gemini_conv = test_client.post(
            "/api/v1/chat/conversations",
            headers=headers_a,
            json={"title": "Gemini Stream Test", "project_id": proj_id},
        ).json()
        gemini_sse = [
            'data: {"candidates":[{"content":{"parts":[{"text":"Torque "}]}}]}',
            'data: {"candidates":[{"content":{"parts":[{"text":"verified."}]}}],"usageMetadata":{"totalTokenCount":12}}',
        ]
        _patch_openai_transport(
            monkeypatch,
            lambda m, u, h, j: _FakeStreamResponse(200, gemini_sse),
        )
        g_stream = test_client.post(
            f"/api/v1/chat/conversations/{gemini_conv['id']}/stream",
            headers=headers_a,
            json={"content": "Confirm actuator torque"},
        )
        assert g_stream.status_code == 200
        assert "Torque verified." in g_stream.text

        # Anthropic status check
        os.environ["AI_PROVIDER"] = "anthropic"
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-test"
        os.environ["AI_MODEL"] = "claude-3-5-sonnet-latest"
        get_settings.cache_clear()
        st_ant = test_client.get("/api/v1/ai/status", headers=headers_a).json()
        assert st_ant["active_provider"] == "anthropic" and st_ant["configured"] is True

        # Ollama status check + AI memory extraction
        os.environ["AI_PROVIDER"] = "ollama"
        os.environ["OLLAMA_BASE_URL"] = "http://localhost:11434"
        os.environ["AI_MODEL"] = "llama3.1"
        get_settings.cache_clear()
        st_oll = test_client.get("/api/v1/ai/status", headers=headers_a).json()
        assert st_oll["active_provider"] == "ollama" and st_oll["configured"] is True

        extracted_payload = [
            {
                "memory_type": "requirement",
                "title": "Gripper Force Target",
                "content": "Maintain 25N pinch force at 24V supply.",
                "importance": 5,
                "tags": ["robotics", "actuator"],
            }
        ]
        _patch_openai_transport(
            monkeypatch,
            lambda m, u, h, j: httpx.Response(
                200,
                json={"model": "llama3.1", "message": {"content": json.dumps(extracted_payload)}},
            ),
        )
        ext_resp = test_client.post(
            f"/api/v1/projects/{proj_id}/memories/extract",
            headers=headers_a,
            json={"text": "We decided the gripper needs 25N pinch force running from a 24V bus.", "auto_save": True},
        )
        assert ext_resp.status_code == 200, ext_resp.text
        assert len(ext_resp.json()["saved"]) == 1
        saved_mem_id = ext_resp.json()["saved"][0]["id"]

        # Cross-user isolation on project memories and conversations
        assert (
            test_client.get(f"/api/v1/projects/{proj_id}/memories", headers=headers_b).status_code == 403
        )
        conv_a = test_client.post(
            "/api/v1/chat/conversations",
            headers=headers_a,
            json={"title": "Gripper Torque", "project_id": proj_id},
        ).json()
        assert (
            test_client.get(f"/api/v1/chat/conversations/{conv_a['id']}", headers=headers_b).status_code
            == 403
        )

        # Memory deletion by owner
        del_mem = test_client.delete(
            f"/api/v1/projects/{proj_id}/memories/{saved_mem_id}",
            headers=headers_a,
        )
        assert del_mem.status_code == 200
        assert (
            test_client.get(f"/api/v1/projects/{proj_id}/memories", headers=headers_a).json()["total"]
            == 0
        )

        # Mid-stream SSE error event handling (HTTP 401 from provider during stream)
        os.environ["AI_PROVIDER"] = "openai"
        os.environ["OPENAI_API_KEY"] = "sk-bad-stream"
        get_settings.cache_clear()
        _patch_openai_transport(
            monkeypatch,
            lambda m, u, h, j: _FakeStreamResponse(401, [], b'{"error":"bad key"}'),
        )
        err_stream = test_client.post(
            f"/api/v1/chat/conversations/{conv_a['id']}/stream",
            headers=headers_a,
            json={"content": "Check thermal limits"},
        )
        assert err_stream.status_code == 200
        assert "event: error" in err_stream.text
        assert "AI_INVALID_API_KEY" in err_stream.text
    finally:
        os.environ["AI_PROVIDER"] = "none"
        os.environ["AI_MODEL"] = ""
        os.environ["OPENAI_API_KEY"] = ""
        os.environ["ANTHROPIC_API_KEY"] = ""
        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()
