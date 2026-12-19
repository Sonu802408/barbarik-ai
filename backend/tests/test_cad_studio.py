import io
import json
import os
import struct
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.schemas.cad_design import COMPONENT_TYPES


def _auth_headers(client: TestClient, email: str) -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "CAD Engineer", "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _create_project(client: TestClient, headers: dict, name: str) -> str:
    resp = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": name, "category": "robotics", "description": "Step 4 CAD test project"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_cad_crud_components_assembly_analysis_versioning_and_exports(
    test_client: TestClient,
) -> None:
    headers_a = _auth_headers(test_client, "cad_a@barbarik.ai")
    headers_b = _auth_headers(test_client, "cad_b@barbarik.ai")
    proj_id = _create_project(test_client, headers_a, "HexaPod Chassis")

    # 1. Inspect capabilities honestly
    caps = test_client.get("/api/v1/cad/capabilities", headers=headers_a)
    assert caps.status_code == 200
    caps_data = caps.json()
    for fmt in ("stl", "obj", "glb", "3mf", "scad", "fcmacro", "json"):
        assert caps_data["supported_export_formats"][fmt]["supported"] is True
    assert set(COMPONENT_TYPES).issubset(set(caps_data["component_types"]))

    # 2. Build an assembly exercising all 15 mechanical components + parent-child joints
    parts = [
        {
            "id": "root_enc",
            "name": "Chassis Enclosure",
            "component_type": "enclosure",
            "parent_id": None,
            "layer": "enclosure",
            "visible": True,
            "transform": {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
            "params": {"length": 110, "width": 70, "height": 30, "wall_thickness": 2.5, "mounting_points": 4},
            "tolerance_mm": 0.2,
            "material_id": "aluminum_6061",
            "color": "#94a3b8",
            "metalness": 0.85,
            "roughness": 0.28,
            "joint": {"type": "fixed", "axis": "y", "min_limit": 0, "max_limit": 0, "current_value": 0},
        }
    ]
    mech_types = [
        "screw",
        "nut",
        "bolt",
        "bracket",
        "hinge",
        "gear",
        "shaft",
        "bearing",
        "mounting_plate",
        "button",
        "connector",
        "ventilation",
        "battery_compartment",
        "sensor_mount",
    ]
    for idx, ctype in enumerate(mech_types, start=1):
        parts.append(
            {
                "id": f"part_{ctype}",
                "name": f"Test {ctype}",
                "component_type": ctype,
                "parent_id": "root_enc",
                "layer": "fasteners" if ctype in ("screw", "nut", "bolt", "gear", "shaft", "bearing") else "enclosure",
                "visible": True,
                "transform": {"position": [idx * 14.0, 12.0, 0.0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
                "params": {"length": 20, "width": 16, "height": 10, "thickness": 3, "diameter": 14, "teeth": 16, "bore_diameter": 5, "wall_thickness": 2},
                "tolerance_mm": 0.2,
                "material_id": "stainless_304" if ctype in ("screw", "bolt", "bearing", "shaft") else "abs_plastic",
                "color": "#cbd5e1",
                "metalness": 0.8,
                "roughness": 0.3,
                "joint": {
                    "type": "revolute" if ctype == "gear" else ("slider" if ctype == "button" else "fixed"),
                    "axis": "y",
                    "min_limit": -90,
                    "max_limit": 90,
                    "current_value": 15 if ctype == "gear" else 0,
                },
            }
        )

    created = test_client.post(
        "/api/v1/cad/designs",
        headers=headers_a,
        json={
            "name": "HexaPod Assembly",
            "project_id": proj_id,
            "scene_json": {"parts": parts},
        },
    )
    assert created.status_code == 201, created.text
    design = created.json()
    did = design["id"]
    assert design["project_id"] == proj_id
    assert design["analysis_json"]["part_count"] == 15
    assert design["analysis_json"]["approximate_volume_mm3"] > 0
    assert design["analysis_json"]["approximate_mass_g"] > 0
    assert design["analysis_json"]["is_approximate_estimate"] is True
    assert design["analysis_json"]["manufacturing_validated"] is False

    # Cross-user isolation
    assert test_client.get(f"/api/v1/cad/designs/{did}", headers=headers_b).status_code == 403

    # Verify project association synced into Project.cad_metadata_json
    proj_detail = test_client.get(f"/api/v1/projects/{proj_id}", headers=headers_a).json()
    assert proj_detail["cad_metadata_json"]["active_design_id"] == did

    # 3. Edit parameters, create version snapshot, duplicate, and restore
    parts[0]["params"]["length"] = 125.0
    updated = test_client.patch(
        f"/api/v1/cad/designs/{did}",
        headers=headers_a,
        json={"scene_json": {"parts": parts}, "create_version_snapshot": True, "commit_note": "Widened chassis"},
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2

    versions = test_client.get(f"/api/v1/cad/designs/{did}/versions", headers=headers_a).json()
    assert len(versions) == 2
    v1_id = versions[-1]["id"]

    restored = test_client.post(f"/api/v1/cad/designs/{did}/versions/{v1_id}/restore", headers=headers_a)
    assert restored.status_code == 200 and restored.json()["version"] == 3

    dup = test_client.post(
        f"/api/v1/cad/designs/{did}/duplicate",
        headers=headers_a,
        json={"name": "HexaPod Variant B", "project_id": proj_id},
    )
    assert dup.status_code == 201 and dup.json()["parent_design_id"] == did

    # 4. Verify real binary & source exports
    stl_res = test_client.post(f"/api/v1/cad/designs/{did}/export", headers=headers_a, json={"format": "stl"})
    assert stl_res.status_code == 200
    tri_count = struct.unpack("<I", stl_res.content[80:84])[0]
    assert tri_count > 100
    assert len(stl_res.content) == 84 + 50 * tri_count

    obj_res = test_client.post(f"/api/v1/cad/designs/{did}/export", headers=headers_a, json={"format": "obj"})
    assert obj_res.status_code == 200 and b"g Chassis_Enclosure" in obj_res.content

    glb_res = test_client.post(f"/api/v1/cad/designs/{did}/export", headers=headers_a, json={"format": "glb"})
    assert glb_res.status_code == 200 and glb_res.content[:4] == b"glTF"

    threemf_res = test_client.post(f"/api/v1/cad/designs/{did}/export", headers=headers_a, json={"format": "3mf"})
    assert threemf_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(threemf_res.content), "r") as zf:
        assert "3D/3dmodel.model" in zf.namelist()

    scad_res = test_client.post(f"/api/v1/cad/designs/{did}/export", headers=headers_a, json={"format": "scad"})
    assert scad_res.status_code == 200 and b"difference()" in scad_res.content

    fc_res = test_client.post(f"/api/v1/cad/designs/{did}/export", headers=headers_a, json={"format": "fcmacro"})
    assert fc_res.status_code == 200 and b"import Part" in fc_res.content

    # Save export directly to Project Vault
    vault_res = test_client.post(
        f"/api/v1/cad/designs/{did}/export",
        headers=headers_a,
        json={"format": "stl", "save_to_project": True},
    )
    assert vault_res.status_code == 200
    fid = vault_res.json()["id"]
    dl = test_client.get(f"/api/v1/projects/{proj_id}/files/{fid}/download", headers=headers_a)
    assert dl.status_code == 200 and len(dl.content) == len(stl_res.content)

    # Honest STEP check: if FreeCAD/OCCT is unavailable, must fail explicitly (never fake STEP)
    if not caps_data["supported_export_formats"]["step"]["supported"]:
        step_res = test_client.post(f"/api/v1/cad/designs/{did}/export", headers=headers_a, json={"format": "step"})
        assert step_res.status_code == 503
        assert step_res.json()["code"] == "CAD_TOOL_UNAVAILABLE"


def test_cad_generation_pipelines(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers(test_client, "cad_gen@barbarik.ai")
    proj_id = _create_project(test_client, headers, "Gen Enclosure")

    # 1. Parametric mode works deterministically
    param_res = test_client.post(
        "/api/v1/cad/generate",
        headers=headers,
        json={
            "mode": "parametric",
            "prompt": "Compact sensor enclosure",
            "project_id": proj_id,
            "params": {"length": 90, "width": 60, "height": 28, "wall_thickness": 2.5},
        },
    )
    assert param_res.status_code == 201, param_res.text
    assert param_res.json()["generation_meta_json"]["method"] == "parametric_cad_builder"

    # 2. Unconfigured external Text-to-3D must fail transparently
    ext_res = test_client.post(
        "/api/v1/cad/generate",
        headers=headers,
        json={"mode": "text_to_3d_external", "prompt": "Organic drone shell"},
    )
    assert ext_res.status_code == 503
    assert ext_res.json()["code"] == "EXTERNAL_3D_PROVIDER_NOT_CONFIGURED"

    # 3. AI-assisted parametric generation with configured provider
    os.environ["AI_PROVIDER"] = "gemini"
    os.environ["GEMINI_API_KEY"] = "AIza-cad-test"
    get_settings.cache_clear()

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            payload = {
                "name": "AI Sensor Housing",
                "parts": [
                    {
                        "id": "ai_box",
                        "name": "AI Housing",
                        "component_type": "enclosure",
                        "parent_id": None,
                        "layer": "enclosure",
                        "visible": True,
                        "transform": {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
                        "params": {"length": 70, "width": 50, "height": 22, "wall_thickness": 2.0, "mounting_points": 4},
                        "tolerance_mm": 0.2,
                        "material_id": "pa12_cf",
                        "color": "#18181b",
                        "metalness": 0.2,
                        "roughness": 0.5,
                        "joint": {"type": "fixed", "axis": "y", "min_limit": 0, "max_limit": 0, "current_value": 0},
                    }
                ],
            }
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": f"```json\n{json.dumps(payload)}\n```"}]}}]},
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    try:
        ai_res = test_client.post(
            "/api/v1/cad/generate",
            headers=headers,
            json={"mode": "ai_parametric", "prompt": "PA12-CF sensor enclosure", "project_id": proj_id},
        )
        assert ai_res.status_code == 201, ai_res.text
        assert ai_res.json()["name"] == "AI Sensor Housing"
        assert ai_res.json()["generation_meta_json"]["manufacturing_validated"] is False
    finally:
        os.environ["AI_PROVIDER"] = "none"
        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()
