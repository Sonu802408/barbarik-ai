from fastapi.testclient import TestClient


def _auth(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Release Engineer", "password": "StrongPassword123!"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_step10_full_lifecycle_dashboard_versioning_security_and_backups(test_client: TestClient) -> None:
    headers = _auth(test_client, "release_lead@barbarik.ai")
    other_headers = _auth(test_client, "other_release@barbarik.ai")

    # 0. Security headers & all 10 modules active
    health = test_client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"

    mods = test_client.get("/api/v1/modules", headers=headers)
    assert mods.status_code == 200
    assert mods.json()["total"] == 10
    assert all(m["status"] == "active" for m in mods.json()["modules"])

    # 1. Create Project (Step 1)
    p = test_client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "name": "Barbarik AirNode Pro",
            "category": "smart_home_iot",
            "description": "Smart indoor air-quality monitor with ESP32, BME280, OLED, and LiPo backup.",
        },
    )
    assert p.status_code == 201
    pid = p.json()["id"]

    # 2. Save Project Memory (Step 2)
    mem = test_client.post(
        f"/api/v1/projects/{pid}/memories",
        headers=headers,
        json={"memory_type": "requirement", "title": "Battery Backup", "content": "Must run 12h on 1200mAh LiPo", "importance": 5},
    )
    assert mem.status_code == 201

    # 3. 3D CAD Design (Step 4)
    cad = test_client.post(
        "/api/v1/cad/designs",
        headers=headers,
        json={"name": "AirNode Shell", "project_id": pid},
    )
    assert cad.status_code == 201
    cad_id = cad.json()["id"]

    # 4. Electronics & PCB (Step 5)
    cir = test_client.post(
        "/api/v1/electronics/circuits",
        headers=headers,
        json={"name": "AirNode PCB", "project_id": pid},
    )
    assert cir.status_code == 201
    cir_id = cir.json()["id"]
    pcb_sync = test_client.post(f"/api/v1/pcb/circuits/{cir_id}/sync-from-schematic", headers=headers)
    assert pcb_sync.status_code == 200

    # 5. Simulation (Step 6)
    sim = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "Thermal Steady Check",
            "domain": "thermal",
            "simulation_type": "enclosure_thermal_network",
            "project_id": pid,
            "cad_design_id": cad_id,
            "inputs_json": {"power_w": 1.2, "ambient_c": 25.0, "enclosure_area_m2": 0.02, "h_conv_w_m2k": 8.5, "t_max_c": 65.0, "duration_s": 120.0},
        },
    )
    assert sim.status_code == 201 and sim.json()["status"] == "completed"

    # 6. Firmware (Step 7)
    fw = test_client.post(
        "/api/v1/firmware/projects",
        headers=headers,
        json={"name": "AirNode FW", "board_id": "esp32_devkit", "framework": "arduino", "project_id": pid, "circuit_design_id": cir_id},
    )
    assert fw.status_code == 201

    # 7. Manufacturing & BOM (Step 8)
    mfg = test_client.post(
        "/api/v1/manufacturing/plans",
        headers=headers,
        json={"name": "AirNode Pilot BOM", "project_id": pid, "cad_design_id": cad_id, "circuit_design_id": cir_id, "currency": "USD", "production_quantity": 25},
    )
    assert mfg.status_code == 201

    # 8. Multi-Agent Review & Approval (Step 9)
    agent_run = test_client.post(
        "/api/v1/agents/runs",
        headers=headers,
        json={"project_id": pid, "archetype": "iot_sensor", "goal": "Final integrated engineering verification of AirNode Pro."},
    )
    assert agent_run.status_code == 201
    appr_id = agent_run.json()["approvals"][0]["id"]
    dec = test_client.post(
        f"/api/v1/agents/approvals/{appr_id}/decide",
        headers=headers,
        json={"decision": "approved", "decision_note": "Release approved."},
    )
    assert dec.status_code == 200

    # 9. Central Project Dashboard & 12-Step Workflow Skip (Step 10)
    dash = test_client.get(f"/api/v1/projects/{pid}/dashboard", headers=headers)
    assert dash.status_code == 200, dash.text
    djson = dash.json()
    assert djson["summary_counts"]["cad_designs"] == 1
    assert djson["summary_counts"]["circuits"] == 1
    assert djson["summary_counts"]["simulations"] == 1
    assert djson["summary_counts"]["firmware_projects"] == 1
    assert djson["summary_counts"]["manufacturing_plans"] == 1
    assert djson["summary_counts"]["agent_runs"] == 1
    assert djson["summary_counts"]["pending_approvals"] == 0
    assert djson["completion_pct"] > 50.0
    assert "Barbarik AirNode Pro" in djson["documentation_dossier_md"]

    skip_res = test_client.patch(
        f"/api/v1/projects/{pid}/workflow-stage",
        headers=headers,
        json={"stage_id": "clarifying_questions", "status": "skipped", "note": "Specs already locked"},
    )
    assert skip_res.status_code == 200
    skipped_stage = next(s for s in skip_res.json()["workflow_stages"] if s["id"] == "clarifying_questions")
    assert skipped_stage["status"] == "skipped"

    # 10. Project Checkpoints, Restore, Export & Import Bundle
    cp = test_client.post(f"/api/v1/projects/{pid}/checkpoints", headers=headers, json={"label": "Release Candidate 1"})
    assert cp.status_code == 201
    cp_id = cp.json()["id"]

    test_client.patch(f"/api/v1/projects/{pid}", headers=headers, json={"name": "AirNode Mutated"})
    restored = test_client.post(f"/api/v1/projects/{pid}/checkpoints/{cp_id}/restore", headers=headers)
    assert restored.status_code == 200 and restored.json()["name"] == "Barbarik AirNode Pro"

    bundle = test_client.get(f"/api/v1/projects/{pid}/export-bundle", headers=headers)
    assert bundle.status_code == 200
    assert bundle.json()["project"]["name"] == "Barbarik AirNode Pro"

    # Cross-owner isolation check on dashboard & export
    assert test_client.get(f"/api/v1/projects/{pid}/dashboard", headers=other_headers).status_code == 403
    assert test_client.get(f"/api/v1/projects/{pid}/export-bundle", headers=other_headers).status_code == 403

    imported = test_client.post("/api/v1/projects/import-bundle", headers=headers, json=bundle.json())
    assert imported.status_code == 201 and "(Imported)" in imported.json()["name"]

    # 11. System Monitoring, User Backup & Storage Cleanup
    mon = test_client.get("/api/v1/system/monitoring", headers=headers)
    assert mon.status_code == 200
    assert mon.json()["service_health"]["database_connected"] is True

    backup = test_client.get("/api/v1/system/backup", headers=headers)
    assert backup.status_code == 200 and backup.json()["project_count"] >= 2

    cleanup = test_client.post("/api/v1/system/storage-cleanup", headers=headers)
    assert cleanup.status_code == 200 and cleanup.json()["cleaned_files"] == 0
