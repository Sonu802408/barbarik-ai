import json
import os

import fitz
import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.schemas.electronics import COMPONENT_CATEGORIES


def _auth(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "EE Engineer", "password": "StrongPassword123!"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _project(client: TestClient, headers: dict, name: str) -> str:
    r = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": name, "category": "smart_home_iot", "description": "Step 5 EE project"},
    )
    assert r.status_code == 201
    return r.json()["id"]


def test_component_library_calculators_and_power_safety(test_client: TestClient) -> None:
    headers = _auth(test_client, "ee_calc@barbarik.ai")

    # 1. Searchable 20-category component database
    comp_all = test_client.get("/api/v1/electronics/components", headers=headers)
    assert comp_all.status_code == 200
    data = comp_all.json()
    assert set(data["categories"]) == set(COMPONENT_CATEGORIES)
    seeded_cats = {item["category"] for item in data["items"]}
    assert seeded_cats == set(COMPONENT_CATEGORIES)

    esp = test_client.get("/api/v1/electronics/components?search=ESP32", headers=headers)
    assert esp.status_code == 200 and esp.json()["total"] >= 1

    # 2. All 10 electrical calculators
    calc_cases = [
        ("ohms_law", {"voltage_v": 5, "resistance_ohm": 1000}, "current_a"),
        ("resistor_network", {"resistors_ohm": [1000, 1000]}, "parallel_ohm"),
        ("voltage_divider", {"v_in_v": 5, "r1_ohm": 10000, "r2_ohm": 10000}, "v_out_v"),
        ("power", {"voltage_v": 12, "current_a": 1.5}, "power_w"),
        ("led_resistor", {"supply_v": 5, "led_vf_v": 2.0, "led_current_ma": 15}, "resistor_ohm"),
        ("battery_capacity", {"capacity_mah": 2000, "avg_load_ma": 100, "nominal_v": 3.7}, "estimated_runtime_h"),
        ("regulator_efficiency", {"v_in_v": 5, "v_out_v": 3.3, "load_current_ma": 200, "regulator_type": "ldo"}, "efficiency_pct"),
        ("rc_circuit", {"resistance_ohm": 10000, "capacitance_uf": 0.1}, "cutoff_freq_hz"),
        ("motor_current", {"mechanical_power_w": 12, "voltage_v": 12, "motor_efficiency": 0.8}, "nominal_current_a"),
        ("trace_width", {"current_a": 2.0, "temp_rise_c": 10, "copper_oz": 1.0, "layer": "external"}, "trace_width_mm"),
    ]
    for calc_name, inputs, expected_key in calc_cases:
        res = test_client.post(
            "/api/v1/electronics/calculate",
            headers=headers,
            json={"calculator": calc_name, "inputs": inputs},
        )
        assert res.status_code == 200, f"{calc_name}: {res.text}"
        body = res.json()
        assert expected_key in body["results"]
        assert body["result_type"] == "calculated_analytical"

    # 3. Battery & power safety (unsafe Li-Ion without BMS must alert)
    unsafe = test_client.post(
        "/api/v1/electronics/power-safety",
        headers=headers,
        json={
            "chemistry": "li_ion",
            "battery_voltage_v": 3.7,
            "nominal_current_ma": 300,
            "peak_current_ma": 900,
            "capacity_mah": 2500,
            "has_bms_protection": False,
            "has_ntc_thermistor": False,
            "has_fuse_or_ptc": False,
        },
    )
    assert unsafe.status_code == 200
    assert unsafe.json()["safety_status"] == "ACTION_REQUIRED"
    assert len(unsafe.json()["critical_safety_alerts"]) == 3


def test_circuit_erc_wiring_datasheet_and_kicad_pcb_workflow(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers_a = _auth(test_client, "pcb_a@barbarik.ai")
    headers_b = _auth(test_client, "pcb_b@barbarik.ai")
    proj_id = _project(test_client, headers_a, "Sensor Node v1")

    # 1. Create baseline circuit, verify ERC & reload
    created = test_client.post(
        "/api/v1/electronics/circuits",
        headers=headers_a,
        json={"name": "ESP32 Sensor Board", "project_id": proj_id},
    )
    assert created.status_code == 201, created.text
    cid = created.json()["id"]
    assert created.json()["erc_drc_json"]["erc_status"] in ("PASS", "PASS_WITH_WARNINGS")

    # Cross-user isolation
    assert test_client.get(f"/api/v1/electronics/circuits/{cid}", headers=headers_b).status_code == 403

    # 2. Pin validation / ERC catches 5V->3.3V mismatch and GND short
    bad_sch = {
        "nodes": [
            {
                "id": "uno",
                "refdes": "U1",
                "name": "Arduino Uno",
                "category": "dev_board",
                "symbol_type": "dev_board",
                "value": "Uno",
                "package": "DIP",
                "footprint": "Module:Uno",
                "x": 100,
                "y": 100,
                "pins": [
                    {"pin": "5V", "name": "5V", "type": "power_out", "voltage": "5.0V"},
                    {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
                ],
            },
            {
                "id": "bme",
                "refdes": "U2",
                "name": "BME280",
                "category": "sensor",
                "symbol_type": "sensor",
                "value": "BME280",
                "package": "LGA-8",
                "footprint": "Package_LGA:Bosch_LGA-8",
                "x": 300,
                "y": 100,
                "pins": [
                    {"pin": "VDD", "name": "VDD", "type": "power_in", "voltage": "3.3V"},
                    {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
                ],
            },
        ],
        "wires": [
            {"id": "w_bad", "from_node": "uno", "from_pin": "5V", "to_node": "bme", "to_pin": "VDD", "net_name": "PWR_BAD", "signal_type": "power"},
            {"id": "w_short", "from_node": "uno", "from_pin": "5V", "to_node": "bme", "to_pin": "GND", "net_name": "SHORT", "signal_type": "power"},
        ],
    }
    upd = test_client.patch(
        f"/api/v1/electronics/circuits/{cid}",
        headers=headers_a,
        json={"schematic_json": bad_sch},
    )
    assert upd.status_code == 200
    erc_rules = {e["rule"] for e in upd.json()["erc_drc_json"]["errors"]}
    assert "VOLTAGE_MISMATCH" in erc_rules
    assert "POWER_GND_SHORT" in erc_rules

    # 3. KiCad PCB sync, DRC, and genuine exports
    caps = test_client.get("/api/v1/pcb/capabilities", headers=headers_a).json()
    assert caps["supported_exports"]["kicad_sch"]["supported"] is True
    assert caps["supported_exports"]["kicad_pcb"]["supported"] is True
    assert caps["engineering_checks_support"]["signal_integrity"]["supported"] is False

    synced = test_client.post(f"/api/v1/pcb/circuits/{cid}/sync-from-schematic", headers=headers_a)
    assert synced.status_code == 200
    assert len(synced.json()["pcb_json"]["placements"]) == 2
    drc = synced.json()["erc_drc_json"]["pcb_drc"]
    assert "signal_integrity" in drc["unsupported_checks"]

    sch_file = test_client.post(f"/api/v1/pcb/circuits/{cid}/export", headers=headers_a, json={"format": "kicad_sch"})
    assert sch_file.status_code == 200 and b"(kicad_sch" in sch_file.content

    pcb_file = test_client.post(f"/api/v1/pcb/circuits/{cid}/export", headers=headers_a, json={"format": "kicad_pcb"})
    assert pcb_file.status_code == 200 and b"(kicad_pcb" in pcb_file.content

    bom_file = test_client.post(f"/api/v1/pcb/circuits/{cid}/export", headers=headers_a, json={"format": "bom_csv"})
    assert bom_file.status_code == 200 and b"KiCad_Footprint" in bom_file.content

    vault_pcb = test_client.post(
        f"/api/v1/pcb/circuits/{cid}/export",
        headers=headers_a,
        json={"format": "kicad_pcb", "save_to_project": True},
    )
    assert vault_pcb.status_code == 200 and vault_pcb.json()["category"] == "pcb"

    if not caps["kicad_cli_installed"]:
        gerb = test_client.post(f"/api/v1/pcb/circuits/{cid}/export", headers=headers_a, json={"format": "gerbers"})
        assert gerb.status_code == 503 and gerb.json()["code"] == "KICAD_CLI_UNAVAILABLE"

    # 4. Real PDF Datasheet upload & PyMuPDF page-attributed extraction
    pdf_doc = fitz.open()
    p1 = pdf_doc.new_page()
    p1.insert_text((72, 72), "BME280 Environmental Sensor\nSupply Voltage: 1.71 to 3.6 V\nPackage: LGA-8")
    p2 = pdf_doc.new_page()
    p2.insert_text((72, 72), "Operating Temperature: -40 C to +85 C\nOutput Current: 3.4 uA")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    ds_resp = test_client.post(
        "/api/v1/electronics/datasheets/upload",
        headers=headers_a,
        data={"project_id": proj_id},
        files={"file": ("bme280_ds.pdf", pdf_bytes, "application/pdf")},
    )
    assert ds_resp.status_code == 201, ds_resp.text
    ds = ds_resp.json()
    assert ds["page_count"] == 2
    assert len(ds["extracted_specs_json"]) >= 2
    assert all(sp["page_number"] in (1, 2) for sp in ds["extracted_specs_json"])

    # 5. AI Circuit & Wiring generation (unconfigured 503 + configured Gemini mock)
    os.environ["AI_PROVIDER"] = "none"
    get_settings.cache_clear()
    unconf = test_client.post(
        "/api/v1/electronics/circuits/generate",
        headers=headers_a,
        json={"prompt": "Build an ESP32 telemetry board"},
    )
    assert unconf.status_code == 503

    os.environ["AI_PROVIDER"] = "gemini"
    os.environ["GEMINI_API_KEY"] = "AIza-ee-test"
    get_settings.cache_clear()

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            body_text = json.dumps(kwargs.get("json", {}))
            if "wiring diagram" in body_text.lower():
                out = {
                    "board": "ESP32",
                    "connections": [
                        {
                            "board_pin": "GPIO21",
                            "component": "BME280",
                            "component_pin": "SDI",
                            "signal_name": "I2C_SDA",
                            "voltage": "3.3V",
                            "ground_reference": "GND",
                            "connection_type": "I2C",
                        }
                    ],
                    "power_and_ground_notes": ["Common GND"],
                    "warnings": [],
                }
            else:
                out = {
                    "name": "AI Telemetry Node",
                    "architecture_summary": "3.3V ESP32 + BME280",
                    "schematic": {
                        "nodes": [
                            {"id": "n1", "refdes": "U1", "name": "ESP32", "category": "dev_board", "symbol_type": "dev_board", "value": "ESP32", "package": "DIP", "footprint": "Module:ESP32", "x": 100, "y": 100, "pins": [{"pin": "3V3", "name": "3V3", "type": "power_out", "voltage": "3.3V"}]}
                        ],
                        "wires": [],
                        "notes": "Add decoupling caps.",
                    },
                    "connection_explanations": ["3.3V rail"],
                    "missing_components": ["100nF decoupling capacitor"],
                    "compatibility_warnings": [],
                    "safer_alternatives": [],
                }
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": f"```json\n{json.dumps(out)}\n```"}]}}]},
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    try:
        gen_c = test_client.post(
            "/api/v1/electronics/circuits/generate",
            headers=headers_a,
            json={"prompt": "Build an ESP32 BME280 telemetry board", "project_id": proj_id},
        )
        assert gen_c.status_code == 200, gen_c.text
        assert gen_c.json()["circuit"]["name"] == "AI Telemetry Node"

        wir = test_client.post(
            "/api/v1/electronics/wiring-diagram",
            headers=headers_a,
            json={"board_type": "ESP32", "target_devices": "BME280 sensor"},
        )
        assert wir.status_code == 200
        assert wir.json()["connections"][0]["board_pin"] == "GPIO21"
    finally:
        os.environ["AI_PROVIDER"] = "none"
        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()
