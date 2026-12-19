from fastapi.testclient import TestClient


def _auth(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Chief Engineer", "password": "StrongPassword123!"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _project(client: TestClient, headers: dict, name: str, category: str) -> str:
    r = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": name, "category": category, "description": f"Step 9 multi-agent test: {name}"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_multi_agent_smart_wearable_and_small_robot_with_conflicts_and_retries(test_client: TestClient) -> None:
    headers = _auth(test_client, "agents_lead@barbarik.ai")

    # Verify all 10 specialized agents are registered with distinct tools
    defs = test_client.get("/api/v1/agents/definitions", headers=headers)
    assert defs.status_code == 200
    djson = defs.json()
    assert len(djson) == 10
    agent_ids = {a["id"] for a in djson}
    assert agent_ids == {
        "chief_engineer",
        "mechanical_engineer",
        "electronics_engineer",
        "pcb_engineer",
        "cad_engineer",
        "simulation_engineer",
        "firmware_engineer",
        "ai_software_engineer",
        "manufacturing_engineer",
        "safety_validation_engineer",
    }

    # 1. SMART WEARABLE (clean orchestration across all 10 agents + memory + approval)
    wearable_proj = _project(test_client, headers, "PulseRing Wearable", "wearables")
    w_run = test_client.post(
        "/api/v1/agents/runs",
        headers=headers,
        json={
            "project_id": wearable_proj,
            "archetype": "smart_wearable",
            "goal": "Design a wrist-worn BLE IMU gesture & health wearable with 24h runtime.",
            "constraints": {
                "enclosure_dims_mm": [44.0, 38.0, 14.0],
                "pcb_dims_mm": [30.0, 26.0],
                "battery_dims_mm": [26.0, 20.0, 4.5],
                "battery_capacity_mah": 320.0,
                "target_runtime_hours": 1.5,
                "max_weight_g": 65.0,
            },
        },
    )
    assert w_run.status_code == 201, w_run.text
    wj = w_run.json()
    assert wj["status"] == "awaiting_approval"
    assert len(wj["tasks"]) == 11  # Chief init + 4 Stage1 + 4 Stage2 + Safety + Chief final
    assert all(t["status"] == "completed" for t in wj["tasks"])
    assert any(st["mode"] == "parallel" for st in wj["timeline_json"])
    assert len(wj["messages"]) >= 18

    # Verify real domain tools were invoked (not empty stubs)
    tasks_by_agent = {t["agent_id"]: t for t in wj["tasks"]}
    assert "simulation.run_physics_solver" in tasks_by_agent["simulation_engineer"]["tools_called_json"]
    assert tasks_by_agent["simulation_engineer"]["output_json"]["peak_temp_c"] > 20.0
    assert "firmware.validate_and_compile" in tasks_by_agent["firmware_engineer"]["tools_called_json"]
    assert "manufacturing.recalculate_cost" in tasks_by_agent["manufacturing_engineer"]["tools_called_json"]

    # Verify decision persisted to ProjectMemory
    mems = test_client.get(f"/api/v1/projects/{wearable_proj}/memories", headers=headers)
    assert mems.status_code == 200 and mems.json()["total"] >= 1

    # Approve pending human gate
    appr_id = wj["approvals"][0]["id"]
    decided = test_client.post(
        f"/api/v1/agents/approvals/{appr_id}/decide",
        headers=headers,
        json={"decision": "approved", "decision_note": "Wearable architecture signed off."},
    )
    assert decided.status_code == 200 and decided.json()["status"] == "approved"
    w_after = test_client.get(f"/api/v1/agents/runs/{wj['id']}", headers=headers)
    assert w_after.json()["status"] == "completed"

    # 2. SMALL ROBOT (5V sensor vs 3.3V MCU conflict + motor power conflict + transient failure recovery)
    robot_proj = _project(test_client, headers, "RoverBot MK1", "robotics")
    r_run = test_client.post(
        "/api/v1/agents/runs",
        headers=headers,
        json={
            "project_id": robot_proj,
            "archetype": "small_robot",
            "goal": "Design a 2WD autonomous mobile robot with LiPo pack and 5V ultrasonic sensors.",
            "max_retries": 2,
            "simulate_transient_failure_agent": "simulation_engineer",
            "constraints": {
                "supply_voltage_v": 3.3,
                "sensor_voltage_v": 5.0,
                "motor_current_ma": 3200.0,
                "battery_capacity_mah": 1000.0,
                "target_runtime_hours": 4.0,
            },
        },
    )
    assert r_run.status_code == 201, r_run.text
    rj = r_run.json()
    conflict_ids = {c["id"] for c in rj["conflicts_json"]}
    assert "CONFLICT_VOLTAGE_RAIL" in conflict_ids
    assert "CONFLICT_POWER_BUDGET" in conflict_ids
    sim_task = next(t for t in rj["tasks"] if t["agent_id"] == "simulation_engineer")
    assert sim_task["status"] == "completed"
    assert sim_task["attempts"] == 2
    assert any(a["event_type"] == "retry_recovered" for a in rj["audit_logs"])


def test_multi_agent_iot_and_custom_gadget_security_isolation_and_permissions(test_client: TestClient) -> None:
    headers_a = _auth(test_client, "iot_owner@barbarik.ai")
    headers_b = _auth(test_client, "other_user@barbarik.ai")

    # 3. SENSOR-BASED IOT DEVICE (with secret redaction & cross-project/user isolation)
    iot_proj = _project(test_client, headers_a, "AirSense IoT Node", "smart_home_iot")
    iot_run = test_client.post(
        "/api/v1/agents/runs",
        headers=headers_a,
        json={
            "project_id": iot_proj,
            "archetype": "iot_sensor",
            "goal": "Design Wi-Fi BME280 sensor node. Never expose key sk-1234567890abcdefghijklmnop or AIzaSyDummySecretKeyValue123456789.",
        },
    )
    assert iot_run.status_code == 201, iot_run.text
    ij = iot_run.json()
    assert "sk-123456" not in ij["goal"]
    assert "AIzaSyDummy" not in ij["goal"]
    assert "[REDACTED_" in ij["goal"]

    # User B cannot read User A's run (403 Forbidden)
    forb = test_client.get(f"/api/v1/agents/runs/{ij['id']}", headers=headers_b)
    assert forb.status_code == 403

    # 4. CUSTOM ELECTRONIC GADGET (PCB/battery/enclosure/weight/DFM conflicts + permission denial + gated action + cancel)
    gadget_proj = _project(test_client, headers_a, "PocketDiag Gadget", "original_invention")
    g_run = test_client.post(
        "/api/v1/agents/runs",
        headers=headers_a,
        json={
            "project_id": gadget_proj,
            "archetype": "custom_gadget",
            "goal": "Compact handheld diagnostic controller with tight enclosure.",
            "constraints": {
                "enclosure_dims_mm": [50.0, 40.0, 12.0],
                "pcb_dims_mm": [75.0, 55.0],
                "battery_dims_mm": [60.0, 35.0, 15.0],
                "wall_thickness_mm": 0.6,
                "max_weight_g": 10.0,
                "power_dissipation_w": 18.0,
                "manufacturing_method": "fdm_3d_printing",
            },
        },
    )
    assert g_run.status_code == 201, g_run.text
    gj = g_run.json()
    g_conflicts = {c["id"] for c in gj["conflicts_json"]}
    assert "CONFLICT_PCB_FIT" in g_conflicts
    assert "CONFLICT_BATTERY_FIT" in g_conflicts
    assert "CONFLICT_WEIGHT_TARGET" in g_conflicts
    assert "CONFLICT_THERMAL_LIMIT" in g_conflicts
    assert "CONFLICT_MANUFACTURING_DFM" in g_conflicts

    # Tool permission enforcement: firmware_engineer cannot delete_project_data or run manufacturing.build_bom
    denied = test_client.post(
        "/api/v1/agents/permissions/check",
        headers=headers_a,
        json={"project_id": gadget_proj, "agent_id": "firmware_engineer", "tool_name": "manufacturing.build_bom"},
    )
    assert denied.status_code == 403

    # Request human approval before flashing physical device or purchasing components
    flash_gate = test_client.post(
        f"/api/v1/agents/runs/{gj['id']}/request-approval",
        headers=headers_a,
        json={
            "agent_id": "firmware_engineer",
            "action_type": "flash_physical_device",
            "title": "Flash ESP32-S3 via COM3",
            "description": "Requires user confirmation before writing flash.",
        },
    )
    assert flash_gate.status_code == 201 and flash_gate.json()["status"] == "pending"

    # Cancel workflow endpoint
    cancelled = test_client.post(f"/api/v1/agents/runs/{gj['id']}/cancel", headers=headers_a)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
