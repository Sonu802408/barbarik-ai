import asyncio
import json
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, ValidationError
from app.services.web_knowledge_service import WebKnowledgeService
from app.services.workspace_service import WorkspaceService


def _register_headers(client: TestClient, email: str = "agent@barbarik.ai") -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Agent Test Engineer",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_workspace_service_isolation_and_file_ops() -> None:
    wid = WorkspaceService.resolve_workspace_id(None, "conv-unit-1")
    write_res = WorkspaceService.write_file(
        "user-1",
        wid,
        "index.html",
        "<html><body><h1>Hello Barbarik</h1></body></html>",
    )
    assert write_res["is_html"] is True

    edit_res = WorkspaceService.edit_file("user-1", wid, "index.html", "Hello Barbarik", "Namaste Barbarik")
    assert edit_res["replacements"] == 1

    read_res = WorkspaceService.read_file("user-1", wid, "index.html")
    assert "Namaste Barbarik" in read_res["raw_content"]

    search_res = WorkspaceService.search_files("user-1", wid, "Namaste")
    assert len(search_res["matches"]) == 1

    cmd_res = WorkspaceService.run_command("user-1", wid, 'python -c "print(21 * 2)"')
    assert cmd_res["exit_code"] == 0
    assert "42" in cmd_res["stdout"]

    with pytest.raises(ForbiddenError):
        WorkspaceService.read_file("user-1", wid, "../../outside.txt")

    with pytest.raises(ValidationError):
        WorkspaceService.write_file("user-1", wid, "C:/Windows/win.ini", "nope")


def test_web_knowledge_blocks_private_urls() -> None:
    with pytest.raises(ValidationError):
        asyncio.run(WebKnowledgeService.fetch_webpage("http://127.0.0.1:8000/docs"))
    with pytest.raises(ValidationError):
        asyncio.run(WebKnowledgeService.fetch_webpage("http://localhost:5173/"))


def test_agent_mode_streaming_builds_website_and_previews(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _register_headers(test_client, "agent_stream@barbarik.ai")
    conv_id = test_client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "Website Builder Session"},
    ).json()["id"]

    os.environ["AI_PROVIDER"] = "gemini"
    os.environ["AI_MODEL"] = "gemini-3.5-flash-lite"
    os.environ["GEMINI_API_KEY"] = "AIzaTestAgentKey12345"
    get_settings.cache_clear()

    call_count = {"n": 0}
    captured_requests: list = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers: dict | None = None, json: dict | None = None):
            captured_requests.append(json)
            call_count["n"] += 1
            step = call_count["n"]

            if step == 1:
                return httpx.Response(
                    200,
                    json={
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {
                                            "functionCall": {
                                                "name": "update_plan",
                                                "args": {
                                                    "steps": [
                                                        {"title": "Create website index.html", "status": "in_progress"},
                                                        {"title": "Verify workspace files", "status": "pending"},
                                                    ]
                                                },
                                            },
                                            "thoughtSignature": "sig-step-1",
                                        }
                                    ]
                                }
                            }
                        ]
                    },
                )
            if step == 2:
                return httpx.Response(
                    200,
                    json={
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {
                                            "functionCall": {
                                                "name": "write_file",
                                                "args": {
                                                    "path": "index.html",
                                                    "content": "<!doctype html><html><body><h1>Mera Site</h1></body></html>",
                                                },
                                            }
                                        },
                                        {
                                            "functionCall": {
                                                "name": "update_plan",
                                                "args": {
                                                    "steps": [
                                                        {"title": "Create website index.html", "status": "done"},
                                                        {"title": "Verify workspace files", "status": "done"},
                                                    ]
                                                },
                                            }
                                        },
                                    ]
                                }
                            }
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": "Haan bhai, teri website `index.html` ban gayi hai! Live Website Preview button daba kar dekh le."
                                    }
                                ]
                            }
                        }
                    ]
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    resp = test_client.post(
        f"/api/v1/chat/conversations/{conv_id}/stream",
        headers=headers,
        json={"content": "Mere liye ek simple website bana de", "agent_mode": True},
    )
    assert resp.status_code == 200, resp.text
    raw_sse = resp.text
    assert "event: plan" in raw_sse
    assert "event: tool_call" in raw_sse
    assert "event: tool_result" in raw_sse
    assert "event: done" in raw_sse
    assert "Mera Site" not in raw_sse or "index.html" in raw_sse

    # Verify Gemini thoughtSignature was preserved on turn 2
    turn2_contents = captured_requests[1]["contents"]
    assert any(
        p.get("thoughtSignature") == "sig-step-1"
        for msg in turn2_contents
        if msg.get("role") == "model"
        for p in msg.get("parts", [])
    )

    # Extract done payload and verify workspace preview endpoint
    done_block = [b for b in raw_sse.split("\n\n") if b.startswith("event: done")][0]
    data_line = [l for l in done_block.splitlines() if l.startswith("data:")][0]
    done_msg = json.loads(data_line[5:].strip())
    trace = done_msg["analysis_json"]["agent_trace"]
    assert trace["has_index_html"] is True
    assert "index.html" in trace["files_changed"]
    wid = trace["workspace_id"]
    preview_token = trace["preview_token"]

    files_res = test_client.get(f"/api/v1/chat/workspaces/{wid}/files", headers=headers)
    assert files_res.status_code == 200
    assert files_res.json()["has_index_html"] is True

    preview_res = test_client.get(
        f"/api/v1/chat/workspaces/{wid}/preview/index.html?token={preview_token}"
    )
    assert preview_res.status_code == 200
    assert "Mera Site" in preview_res.text

    os.environ["AI_PROVIDER"] = "none"
    os.environ["GEMINI_API_KEY"] = ""
    get_settings.cache_clear()


def test_agent_mode_project_tools_and_status_completion(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _register_headers(test_client, "projtool@barbarik.ai")
    proj = test_client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "name": "mark1",
            "description": "Smart wearable prototype",
            "category": "wearables",
            "status": "concept",
        },
    ).json()
    conv_id = test_client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "Project Control", "project_id": proj["id"]},
    ).json()["id"]

    os.environ["AI_PROVIDER"] = "gemini"
    os.environ["AI_MODEL"] = "gemini-3.5-flash-lite"
    os.environ["GEMINI_API_KEY"] = "AIzaTestProjToolKey123"
    get_settings.cache_clear()

    step = {"n": 0}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers: dict | None = None, json: dict | None = None):
            step["n"] += 1
            if step["n"] == 1:
                return httpx.Response(
                    200,
                    json={
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {
                                            "functionCall": {
                                                "name": "update_project",
                                                "args": {"project_id": "mark1", "status": "completed"},
                                            }
                                        }
                                    ]
                                }
                            }
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": "Project mark1 ko manufacturing_ready (completed) mark kar diya hai!"}
                                ]
                            }
                        }
                    ]
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    resp = test_client.post(
        f"/api/v1/chat/conversations/{conv_id}/stream",
        headers=headers,
        json={"content": "mark1 project complete kar", "agent_mode": True},
    )
    assert resp.status_code == 200, resp.text
    assert "event: done" in resp.text

    updated_proj = test_client.get(f"/api/v1/projects/{proj['id']}", headers=headers).json()
    assert updated_proj["status"] == "manufacturing_ready"

    os.environ["AI_PROVIDER"] = "none"
    os.environ["GEMINI_API_KEY"] = ""
    get_settings.cache_clear()
