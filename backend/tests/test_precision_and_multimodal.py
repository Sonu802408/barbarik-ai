import asyncio
import base64
import json
import os

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services.multimodal_research_service import MultimodalResearchService
from app.services.precision_engines import PrecisionEngines
from app.services.workspace_service import WorkspaceService


def test_precision_math_finance_science_and_data_engines() -> None:
    # 1. SymPy Math
    eq_res = PrecisionEngines.solve_math("x^2 - 5*x + 6 = 0", mode="solve")
    assert set(eq_res["exact_solutions"]) == {"2", "3"}

    diff_res = PrecisionEngines.solve_math("x^3 + 2*x", mode="diff")
    assert "3*x**2 + 2" in diff_res["exact"]

    conv_res = PrecisionEngines.solve_math("100 C to F", mode="convert")
    assert conv_res["result"] == 212.0

    # 2. Exact Finance
    gst = PrecisionEngines.finance_calc("gst_tax", {"amount": 1000, "tax_rate_percent": 18})
    assert gst["tax_amount"] == "180.00"
    assert gst["total_amount"] == "1180.00"

    emi = PrecisionEngines.finance_calc("emi_loan", {"principal": 100000, "annual_rate_percent": 12, "months": 12})
    assert emi["monthly_emi"] == "8884.88"

    # 3. Chemistry, Physics, Electronics, Network
    chem = PrecisionEngines.science_and_engineering_calc("chemistry", "molar_mass", {"formula": "H2SO4"})
    assert abs(chem["molar_mass_g_per_mol"] - 98.079) < 0.05

    chem_parens = PrecisionEngines.science_and_engineering_calc("chemistry", "molar_mass", {"formula": "Ca(OH)2"})
    assert abs(chem_parens["molar_mass_g_per_mol"] - 74.093) < 0.05

    net = PrecisionEngines.science_and_engineering_calc("network", "subnet", {"cidr": "192.168.1.0/24"})
    assert net["usable_hosts"] == 254
    assert net["broadcast"] == "192.168.1.255"

    elec = PrecisionEngines.science_and_engineering_calc(
        "electronics", "ohms_law", {"voltage_v": 12.0, "resistance_ohm": 4.0}
    )
    assert elec["results"]["current_a"] == 3.0

    # 4. Data Analytics & Decision Matrix
    csv_data = "month,sales\n1,100\n2,120\n3,140\n"
    fc = PrecisionEngines.analyze_data("u-p", "ws-p", csv_data, operation="forecast", target_column="sales", forecast_steps=2)
    assert fc["forecast_next_steps"][0] == pytest.approx(160.0, rel=1e-3)

    matrix_json = json.dumps(
        {
            "criteria": {"speed": 0.6, "cost": 0.4},
            "options": [
                {"name": "Option A", "scores": {"speed": 9, "cost": 6}},
                {"name": "Option B", "scores": {"speed": 6, "cost": 9}},
            ],
        }
    )
    dec = PrecisionEngines.analyze_data("u-p", "ws-p", matrix_json)
    assert dec["winner"]["option"] == "Option A"


def test_sql_security_pdf_and_media_tools() -> None:
    uid = "user-mm-1"
    wid = "ws-mm-1"

    # 1. SQLite Sandbox
    sql_res = MultimodalResearchService.run_sql_sandbox(
        uid,
        wid,
        "CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT, qty INTEGER);"
        "DELETE FROM items;"
        "INSERT INTO items (name, qty) VALUES ('ESP32', 5), ('Sensor', 12);"
        "SELECT name, qty FROM items ORDER BY qty DESC;",
    )
    assert "items" in sql_res["tables"]
    assert sql_res["row_count"] == 2
    assert sql_res["rows"][0] == ["Sensor", 12]

    # 2. Security Scan
    WorkspaceService.write_file(uid, wid, "leaky.py", 'API_KEY = "AIzaSyTestFakeSecretKey12345"\neval("1+1")\n')
    scan_res = MultimodalResearchService.security_scan(uid, wid, "leaky.py")
    rules = {f["rule"] for f in scan_res["findings"]}
    assert "HARDCODED_SECRET" in rules
    assert "DANGEROUS_EXEC" in rules

    # 3. PDF Document Analysis via PyMuPDF
    root = WorkspaceService.get_workspace_root(uid, wid)
    pdf_path = root / "sample.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "BARBARIK AI Precision Report 2026")
    doc.save(str(pdf_path))
    doc.close()

    pdf_res = MultimodalResearchService.analyze_document(uid, wid, "sample.pdf")
    assert pdf_res["type"] == "pdf"
    assert "BARBARIK AI Precision Report" in pdf_res["extracted_pages"][0]["text"]

    # 4. Media & 3D Generation (Image, Edit, WAV, OBJ)
    img_res = asyncio.run(
        MultimodalResearchService.media_and_3d(
            uid, wid, "image_generate", {"prompt": "Smart Drone Architecture", "width": 640, "height": 360}, "poster.png"
        )
    )
    assert img_res["path"] == "poster.png"
    assert (root / "poster.png").is_file()

    edit_res = asyncio.run(
        MultimodalResearchService.media_and_3d(
            uid, wid, "image_edit", {"source_path": "poster.png", "operation": "grayscale"}, "poster_gray.png"
        )
    )
    assert edit_res["path"] == "poster_gray.png"

    wav_res = asyncio.run(
        MultimodalResearchService.media_and_3d(
            uid, wid, "wav_audio", {"frequencies_hz": [440, 554.37], "note_duration_s": 0.15}, "chime.wav"
        )
    )
    assert wav_res["path"] == "chime.wav"
    assert (root / "chime.wav").is_file()

    obj_res = asyncio.run(
        MultimodalResearchService.media_and_3d(
            uid, wid, "model_3d", {"shape": "enclosure", "width": 4.0, "height": 2.0, "depth": 3.0}, "case.obj"
        )
    )
    assert obj_res["path"] == "case.obj"
    assert obj_res["vertex_count"] >= 40
    assert obj_res["face_count"] >= 60
    assert obj_res.get("preview_token")
    assert (root / "case.obj").is_file()

    lamp_res = asyncio.run(
        MultimodalResearchService.media_and_3d(
            uid, wid, "model_3d", {"shape": "lamp", "width": 3.0, "height": 5.0, "depth": 3.0}, "night_lamp.obj"
        )
    )
    assert lamp_res["path"] == "night_lamp.obj"
    assert lamp_res["vertex_count"] > 50
    assert (root / "night_lamp.obj").is_file()

    stl_res = asyncio.run(
        MultimodalResearchService.media_and_3d(
            uid, wid, "model_3d", {"shape": "cylinder", "width": 2.0, "height": 4.0, "depth": 2.0}, "knob.stl"
        )
    )
    assert stl_res["path"] == "knob.stl"
    assert (root / "knob.stl").is_file()
    assert "solid barbarik_cylinder" in (root / "knob.stl").read_text(encoding="utf-8")


def test_chat_attachment_staging_and_math_tool_loop(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reg = test_client.post(
        "/api/v1/auth/register",
        json={"email": "mm@barbarik.ai", "full_name": "MM User", "password": "StrongPassword123!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    conv_id = test_client.post("/api/v1/chat/conversations", headers=headers, json={"title": "MM Chat"}).json()["id"]

    os.environ["AI_PROVIDER"] = "gemini"
    os.environ["AI_MODEL"] = "gemini-3.5-flash-lite"
    os.environ["GEMINI_API_KEY"] = "AIzaTestMMKey12345"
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
                                                "name": "solve_math",
                                                "args": {"expression": "25 * 40 + 18", "mode": "auto"},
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
                json={"candidates": [{"content": {"parts": [{"text": "Exact answer 1018 hai aur file upload ho gayi."}]}}]},
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    sample_b64 = base64.b64encode(b"col1,col2\n10,20\n").decode("ascii")
    resp = test_client.post(
        f"/api/v1/chat/conversations/{conv_id}/stream",
        headers=headers,
        json={
            "content": "Calculate 25*40+18 and inspect file",
            "agent_mode": True,
            "attachments": [{"filename": "data.csv", "mime_type": "text/csv", "base64_data": sample_b64}],
        },
    )
    assert resp.status_code == 200, resp.text
    assert "1018" in resp.text

    wid = WorkspaceService.resolve_workspace_id(None, conv_id)
    files_res = test_client.get(f"/api/v1/chat/workspaces/{wid}/files", headers=headers)
    assert files_res.status_code == 200
    assert any(e["path"] == "uploads/data.csv" for e in files_res.json()["entries"])

    os.environ["AI_PROVIDER"] = "none"
    os.environ["GEMINI_API_KEY"] = ""
    get_settings.cache_clear()


def test_fast_stream_routing_persona_and_laptop_control() -> None:
    from app.services.agent_brain_service import _should_use_direct_fast_stream
    from app.services.engineering_analysis_service import EngineeringAnalysisService
    from app.services.laptop_control_service import LaptopControlService

    assert _should_use_direct_fast_stream("kaisi ho aap aaj", None) is True
    assert _should_use_direct_fast_stream("wo log kya baat kar rahe the", None) is True
    assert _should_use_direct_fast_stream("Check my laptop battery and RAM", None) is False
    assert _should_use_direct_fast_stream("What is 25 * 16?", None) is False
    assert _should_use_direct_fast_stream("Create 3D night lamp model", None) is False

    prompt = EngineeringAnalysisService.build_system_prompt("intermediate", "Active Project Context: None")
    assert "Boss" in prompt and "Sonu" in prompt
    assert "NEVER call the user 'janu'" in prompt

    sys_info = LaptopControlService.execute("system_info")
    if os.name == "nt":
        assert sys_info["ok"] is True
        assert sys_info.get("ram_total_gb", 0) > 0
        assert isinstance(sys_info.get("disks"), list)
    else:
        assert sys_info.get("bridge_required") is True


def test_companion_growth_and_family_relationships(test_client: TestClient) -> None:
    reg = test_client.post(
        "/api/v1/auth/register",
        json={"email": "sonu_boss@barbarik.ai", "full_name": "Sonu Kumar", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    prof = test_client.get("/api/v1/companion/profile", headers=headers)
    assert prof.status_code == 200
    assert prof.json()["boss_name"] == "Sonu"
    assert prof.json()["maturity_stage"] == 1

    rel = test_client.post(
        "/api/v1/companion/relationships",
        headers=headers,
        json={"person_name": "Rajeshwar", "relation_role": "father", "notes": "Morning chai lover"},
    )
    assert rel.status_code == 201
    assert rel.json()["how_to_address"] == "Papa ji"
    assert rel.json()["respect_level"] == "highest_respect"

    for idx in range(3):
        ls = test_client.post(
            "/api/v1/companion/lessons",
            headers=headers,
            json={"lesson": f"Always prioritize Boss happiness #{idx}"},
        )
        assert ls.status_code == 200

    updated = test_client.get("/api/v1/companion/profile", headers=headers).json()
    assert updated["experience_points"] >= 50
    assert updated["maturity_stage"] >= 2
    assert len(updated["relationships"]) == 1
    assert len(updated["learned_lessons"]) == 3


def test_pdf_studio_12_pdf_upload_compact_pack_watermark_and_ad(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reg = test_client.post(
        "/api/v1/auth/register",
        json={"email": "pdf_boss@barbarik.ai", "full_name": "Sonu Boss", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    conv_id = test_client.post("/api/v1/chat/conversations", headers=headers, json={"title": "PDF Merge Test"}).json()["id"]

    # Build 12 separate PDFs where each only fills the top ~20% of an A4 page
    attachments = []
    for idx in range(1, 13):
        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        page.insert_text((48, 60), f"Tech Karma Note #{idx}", fontsize=14)
        page.insert_text((48, 86), f"Topic {idx}: Important formula and practice summary for print.", fontsize=11)
        pdf_bytes = doc.tobytes()
        doc.close()
        attachments.append(
            {
                "filename": f"note_{idx}.pdf",
                "mime_type": "application/pdf",
                "base64_data": base64.b64encode(pdf_bytes).decode("ascii"),
            }
        )

    os.environ["AI_PROVIDER"] = "gemini"
    os.environ["AI_MODEL"] = "gemini-3.5-flash-lite"
    os.environ["GEMINI_API_KEY"] = "AIzaTestPdfKey12345"
    get_settings.cache_clear()

    step = {"n": 0}

    class FakePdfClient:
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
                                                "name": "pdf_studio",
                                                "args": {
                                                    "action": "merge_and_pack",
                                                    "output_path": "tech_karma_merged.pdf",
                                                    "compact_pack": True,
                                                    "watermark_text": "TECH KARMA CLASSES",
                                                    "ad_header": "Tech Karma Classes — Smart Coaching Notes",
                                                    "ad_footer": "Enroll at Tech Karma Classes | Print-Saver Edition",
                                                },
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
                json={"candidates": [{"content": {"parts": [{"text": "Boss, 12 PDFs merge aur space-align ho gayi hain Tech Karma Classes watermark ke saath!"}]}}]},
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakePdfClient)

    resp = test_client.post(
        f"/api/v1/chat/conversations/{conv_id}/stream",
        headers=headers,
        json={
            "content": "In 12 PDFs ko merge kar do, space bacha kar align karo aur Tech Karma classes ka watermark & advertisement lagao",
            "agent_mode": True,
            "attachments": attachments,
        },
    )
    assert resp.status_code == 200, resp.text
    assert "tech_karma_merged.pdf" in resp.text

    wid = WorkspaceService.resolve_workspace_id(None, conv_id)
    preview_res = test_client.get(
        f"/api/v1/chat/workspaces/{wid}/preview/tech_karma_merged.pdf",
        headers=headers,
    )
    assert preview_res.status_code == 200
    assert "application/pdf" in preview_res.headers.get("content-type", "")

    merged_doc = pymupdf.open(stream=preview_res.content, filetype="pdf")
    assert 1 <= len(merged_doc) <= 5, f"Expected compact packing to save >50% pages, got {len(merged_doc)}"
    full_text = "\n".join(pg.get_text() for pg in merged_doc)
    merged_doc.close()

    assert "TECH KARMA CLASSES" in full_text
    assert "Tech Karma Classes - Smart Coaching Notes" in full_text
    assert "Enroll at Tech Karma Classes | Print-Saver Edition" in full_text
    assert "Tech Karma Note #1" in full_text
    assert "Tech Karma Note #12" in full_text

    os.environ["AI_PROVIDER"] = "none"
    os.environ["GEMINI_API_KEY"] = ""
    get_settings.cache_clear()


def test_video_studio_multi_youtube_cut_paste_split_reorder_and_script(test_client, monkeypatch):
    import asyncio
    import uuid
    from app.services.video_studio_service import (
        VideoStudioService,
        extract_all_youtube_urls,
        extract_youtube_id,
    )

    assert extract_youtube_id("https://youtu.be/dQw4w9WgXcQ?t=10") == "dQw4w9WgXcQ"
    assert extract_youtube_id("https://www.youtube.com/shorts/abcdefghijk") == "abcdefghijk"
    extracted = extract_all_youtube_urls(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ https://youtu.be/9bZkp7q19f0"
    )
    assert len(extracted) == 2

    async def fake_meta(url_or_id: str):
        vid = extract_youtube_id(url_or_id)
        return {
            "video_id": vid,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "embed_url": f"https://www.youtube.com/embed/{vid}",
            "thumbnail_url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "title": f"Demo Video {vid}",
            "author": "Tech Karma",
        }

    monkeypatch.setattr("app.services.video_studio_service.fetch_youtube_metadata", fake_meta)

    uid = "test_user_vid"
    wid = f"vid_ws_{uuid.uuid4().hex[:8]}"

    res1 = asyncio.run(
        VideoStudioService.apply_action(
            user_id=uid,
            workspace_id=wid,
            action="cut_and_paste",
            project_name="My 3-Video Mix",
            video_urls=[
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "https://youtu.be/9bZkp7q19f0",
                "https://www.youtube.com/shorts/abcdefghijk",
            ],
            clips=[
                {"video_url": "1", "start": "0:10", "end": "0:40", "label": "Intro"},
                {"video_url": "2", "start": "1:05", "end": "1:35", "label": "Main Part"},
                {"video_url": "https://www.youtube.com/shorts/abcdefghijk", "start": "0:05", "end": "0:25", "label": "Outro"},
            ],
        )
    )
    assert res1["sources_count"] == 3
    assert res1["clips_count"] == 3
    assert res1["total_duration_sec"] == 80.0

    # Split clip 1, update clip 3, reorder
    res2 = asyncio.run(
        VideoStudioService.apply_action(
            user_id=uid,
            workspace_id=wid,
            action="split_clip",
            clip_index=1,
            split_at="0:25",
        )
    )
    assert res2["clips_count"] == 4

    res3 = asyncio.run(
        VideoStudioService.apply_action(
            user_id=uid,
            workspace_id=wid,
            action="reorder_clips",
            order=[2, 1, 4, 3],
        )
    )
    assert res3["project"]["clips"][0]["label"].endswith("(B)")

    reg = test_client.post(
        "/api/v1/auth/register",
        json={"email": "video_boss@barbarik.ai", "full_name": "Sonu Boss", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    script_res = test_client.post(
        "/api/v1/video-studio/export-script",
        headers=headers,
        json={"project": res3["project"], "platform": "windows"},
    )
    assert script_res.status_code == 200
    body = script_res.json()
    assert body["filename"] == "barbarik_youtube_cut_paste.bat"
    assert "yt-dlp" in body["script"]
    assert "ffmpeg" in body["script"]

