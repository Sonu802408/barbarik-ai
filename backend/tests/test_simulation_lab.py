import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


def _auth(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Sim Engineer", "password": "StrongPassword123!"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _project(client: TestClient, headers: dict, name: str) -> str:
    r = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": name, "category": "robotics", "description": "Step 6 Simulation test project"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_simulation_capabilities_and_honest_external_guards(test_client: TestClient) -> None:
    headers = _auth(test_client, "sim_caps@barbarik.ai")
    proj_id = _project(test_client, headers, "Sim Rover Alpha")

    caps = test_client.get("/api/v1/simulations/capabilities", headers=headers)
    assert caps.status_code == 200, caps.text
    cjson = caps.json()
    assert cjson["built_in_runtime"]["solvers_ready"] is True
    assert len(cjson["implementation_matrix"]) == 6
    assert "aluminum_6061_t6" in {m["id"] for m in cjson["materials"]}

    # 1. Requesting missing external ngspice must return 503 and record failed status cleanly
    ng_fail = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "External ngspice check",
            "domain": "electronics",
            "simulation_type": "rc_transient",
            "requested_engine": "ngspice",
            "project_id": proj_id,
            "inputs_json": {"v_in": 5.0, "r_ohm": 1000.0, "c_uf": 10.0},
        },
    )
    assert ng_fail.status_code == 503
    assert ng_fail.json()["code"] == "SIMULATION_TOOL_UNAVAILABLE"

    # 2. Requesting missing FreeCAD FEM / CalculiX must fail cleanly (503) instead of faking FEA
    fem_fail = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "External CalculiX check",
            "domain": "mechanical",
            "simulation_type": "static_structural",
            "requested_engine": "calculix",
            "project_id": proj_id,
            "inputs_json": {
                "material": "aluminum_6061_t6",
                "boundary_condition": "cantilever_fixed_free",
                "load_n": 90.0,
            },
        },
    )
    assert fem_fail.status_code == 503
    assert fem_fail.json()["code"] == "FEM_SOLVER_UNAVAILABLE"

    # 3. Requesting missing Gazebo must fail cleanly (503) instead of faking physics
    gz_fail = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "External Gazebo check",
            "domain": "robotics",
            "simulation_type": "differential_drive_nav",
            "requested_engine": "gazebo",
            "project_id": proj_id,
            "inputs_json": {"robot_mass_kg": 4.0},
        },
    )
    assert gz_fail.status_code == 503
    assert gz_fail.json()["code"] == "ROBOTICS_SIM_UNAVAILABLE"

    # 4. Mechanical validation guard: must require material, boundary_condition, load_n
    mech_missing = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "Missing Params FEA",
            "domain": "mechanical",
            "simulation_type": "static_structural",
            "inputs_json": {"length_mm": 120.0},
        },
    )
    assert mech_missing.status_code == 422
    assert mech_missing.json()["code"] == "VALIDATION_ERROR"


def test_all_six_simulation_domains_execution_storage_export_and_compare(test_client: TestClient) -> None:
    headers = _auth(test_client, "sim_runner@barbarik.ai")
    proj_id = _project(test_client, headers, "Multi-Domain Wearable")

    # Link a CAD design & Circuit design from earlier steps to test project/design version association
    cad_res = test_client.post(
        "/api/v1/cad/designs",
        headers=headers,
        json={
            "name": "Sensor Bracket CAD",
            "project_id": proj_id,
            "scene_json": {
                "parameters": {"length": 110, "width": 24, "height": 4},
                "parts": [
                    {"id": "p1", "name": "Housing", "position": [0, 15, 0], "scale": [1, 1, 1]},
                    {"id": "p2", "name": "Battery", "position": [4, 6, 0], "scale": [1.2, 1, 1]},
                ],
                "joints": [],
            },
        },
    )
    assert cad_res.status_code == 201
    cad_id = cad_res.json()["id"]

    cir_res = test_client.post(
        "/api/v1/electronics/circuits",
        headers=headers,
        json={"name": "Motor Control Board", "project_id": proj_id},
    )
    assert cir_res.status_code == 201
    cir_id = cir_res.json()["id"]

    # 1. Electronics DC Motor Control + Circuit association
    elec = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "PWM Motor Run 1",
            "domain": "electronics",
            "simulation_type": "dc_motor_control",
            "project_id": proj_id,
            "circuit_design_id": cir_id,
            "inputs_json": {"v_supply": 12.0, "duty_pct": 80.0, "load_torque_nm": 0.025},
        },
    )
    assert elec.status_code == 201, elec.text
    ej = elec.json()
    assert ej["status"] == "completed"
    assert ej["ran_real_solver"] is True
    assert ej["circuit_design_id"] == cir_id and ej["circuit_version"] == 1
    assert ej["results_json"]["metrics"]["steady_rpm"] > 100
    assert len(ej["results_json"]["series"]) == 90

    # Export SPICE .cir artifact & save report to project vault
    cir_exp = test_client.post(
        f"/api/v1/simulations/runs/{ej['id']}/export",
        headers=headers,
        json={"format": "spice_cir", "save_to_project": False},
    )
    assert cir_exp.status_code == 200 and "* BARBARIK" in cir_exp.text

    md_vault = test_client.post(
        f"/api/v1/simulations/runs/{ej['id']}/export",
        headers=headers,
        json={"format": "report_md", "save_to_project": True},
    )
    assert md_vault.status_code == 201 if md_vault.status_code == 201 else md_vault.status_code == 200
    assert md_vault.json()["original_filename"].endswith("_report.md")

    # 2. Mechanical FEA + Modal + CAD association
    mech1 = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "Bracket Aluminum FEA",
            "domain": "mechanical",
            "simulation_type": "static_structural",
            "project_id": proj_id,
            "cad_design_id": cad_id,
            "inputs_json": {"material": "aluminum_6061_t6", "boundary_condition": "cantilever_fixed_free", "load_n": 40.0},
        },
    )
    assert mech1.status_code == 201, mech1.text
    m1 = mech1.json()
    assert m1["cad_design_id"] == cad_id and m1["cad_version"] == 1
    assert m1["results_json"]["metrics"]["factor_of_safety"] > 1.0
    assert len(m1["results_json"]["metrics"]["modal_freqs_hz"]) == 4

    mech2 = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "Bracket ABS FEA",
            "domain": "mechanical",
            "simulation_type": "static_structural",
            "project_id": proj_id,
            "cad_design_id": cad_id,
            "inputs_json": {"material": "abs_plastic", "boundary_condition": "cantilever_fixed_free", "load_n": 40.0},
        },
    )
    assert mech2.status_code == 201

    # Compare the two mechanical runs deterministically
    comp = test_client.post(
        "/api/v1/simulations/runs/compare",
        headers=headers,
        json={"run_ids": [m1["id"], mech2.json()["id"]], "include_ai_summary": False},
    )
    assert comp.status_code == 200
    assert len(comp.json()["metric_comparison"]) >= 5

    # 3. Thermal RC Network & Heatsink sizing
    therm = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "PMIC Thermal Check",
            "domain": "thermal",
            "simulation_type": "heatsink_sizing",
            "project_id": proj_id,
            "inputs_json": {"power_w": 12.0, "ambient_c": 30.0, "r_jc_c_w": 1.8, "r_cs_c_w": 0.5, "r_sa_c_w": 9.0, "t_max_c": 115.0},
        },
    )
    assert therm.status_code == 201
    assert therm.json()["results_json"]["metrics"]["steady_junction_c"] > 100.0
    assert len(therm.json()["report_json"]["failed_conditions"]) >= 1

    # 4. Robotics Nav + URDF/SDF Export
    robo = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "Rover Nav Avoidance",
            "domain": "robotics",
            "simulation_type": "differential_drive_nav",
            "project_id": proj_id,
            "inputs_json": {"target_x_m": 3.5, "target_y_m": 2.0},
        },
    )
    assert robo.status_code == 201
    urdf_exp = test_client.post(
        f"/api/v1/simulations/runs/{robo.json()['id']}/export",
        headers=headers,
        json={"format": "urdf", "save_to_project": False},
    )
    assert urdf_exp.status_code == 200 and "<robot name=" in urdf_exp.text

    # 5. Motion & Physics (CoG from linked CAD parts)
    phys = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "CAD Composite CoG Check",
            "domain": "motion_physics",
            "simulation_type": "cog_stability_analysis",
            "project_id": proj_id,
            "cad_design_id": cad_id,
            "inputs_json": {"footprint_width_mm": 100.0, "footprint_depth_mm": 120.0},
        },
    )
    assert phys.status_code == 201
    assert len(phys.json()["results_json"]["metrics"]["cog_mm"]) == 3

    # 6. Environmental Estimate (explicit non-certification disclaimer)
    env = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "Battery Runtime Estimate",
            "domain": "environmental",
            "simulation_type": "battery_runtime",
            "project_id": proj_id,
            "inputs_json": {"capacity_mah": 2500.0, "active_ma": 200.0, "sleep_ma": 2.0, "duty_cycle_pct": 40.0},
        },
    )
    assert env.status_code == 201
    assert env.json()["results_json"]["metrics"]["ip_rating_certified"] is False
    assert "ESTIMATE ONLY" in env.json()["report_json"]["warnings"][0]

    # Verify Project simulation_summary_json was updated
    proj_det = test_client.get(f"/api/v1/projects/{proj_id}", headers=headers)
    assert proj_det.status_code == 200
    assert proj_det.json()["simulation_summary_json"]["total_runs"] >= 7


def test_simulation_cancellation_delete_and_ai_assistant(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _auth(test_client, "sim_ai@barbarik.ai")
    proj_id = _project(test_client, headers, "Cancel & AI Test")

    # 1. Cooperative mid-execution cancellation & explicit /cancel endpoint
    c_run = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "Cancelled Thermal Run",
            "domain": "thermal",
            "simulation_type": "component_junction",
            "project_id": proj_id,
            "inputs_json": {"power_w": 5.0},
            "simulate_cancel_at_step": 2,
        },
    )
    assert c_run.status_code == 201
    assert c_run.json()["status"] == "cancelled"
    assert c_run.json()["ran_real_solver"] is False

    # Normal completed run to explain & delete
    ok_run = test_client.post(
        "/api/v1/simulations/runs",
        headers=headers,
        json={
            "name": "RC Filter Benchmark",
            "domain": "electronics",
            "simulation_type": "rc_transient",
            "project_id": proj_id,
            "inputs_json": {"v_in": 5.0, "r_ohm": 1000.0, "c_uf": 10.0},
        },
    )
    assert ok_run.status_code == 201
    run_id = ok_run.json()["id"]

    cancel_ep = test_client.post(f"/api/v1/simulations/runs/{run_id}/cancel", headers=headers)
    assert cancel_ep.status_code == 200 and cancel_ep.json()["cancel_requested"] is True

    # 2. AI Simulation Assistant: honest unconfigured guard first
    old_key = get_settings().GEMINI_API_KEY
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    ai_no_key = test_client.post(
        "/api/v1/simulations/ai/recommend",
        headers=headers,
        json={"project_id": proj_id, "goal": "Validate motor driver thermal & shock."},
    )
    assert ai_no_key.status_code == 503
    assert ai_no_key.json()["code"] == "AI_NOT_CONFIGURED"

    # 3. AI Assistant with mocked Gemini response confirming real run data is injected
    captured_payloads = []

    async def fake_post(self, url, json=None, headers=None, **kwargs):
        captured_payloads.append(json)
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "Based on cutoff_freq_hz=15.92 Hz, select a faster sampling rate."}]}}],
                "usageMetadata": {"totalTokenCount": 42},
            },
            request=httpx.Request("POST", str(url)),
        )

    monkeypatch.setenv("GEMINI_API_KEY", "test-sim-key-0000000")
    get_settings.cache_clear()
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    ai_rec = test_client.post(
        "/api/v1/simulations/ai/recommend",
        headers=headers,
        json={"project_id": proj_id, "goal": "Verify RC step settling and enclosure drop shock."},
    )
    assert ai_rec.status_code == 200

    ai_exp = test_client.post(
        "/api/v1/simulations/ai/explain",
        headers=headers,
        json={"run_id": run_id, "question": "Summarize RC timing and suggest improvements."},
    )
    assert ai_exp.status_code == 200
    assert "cutoff_freq_hz" in ai_exp.json()["explanation"]
    assert "15.92" in str(captured_payloads[-1])

    # Delete run cleanup
    del_res = test_client.delete(f"/api/v1/simulations/runs/{run_id}", headers=headers)
    assert del_res.status_code == 204
    if old_key:
        monkeypatch.setenv("GEMINI_API_KEY", old_key)
    get_settings.cache_clear()
