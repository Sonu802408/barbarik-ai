import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


def _auth(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "FW Engineer", "password": "StrongPassword123!"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _project(client: TestClient, headers: dict, name: str) -> str:
    r = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": name, "category": "smart_home_iot", "description": "Step 7 Firmware test project"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_firmware_toolchain_compile_static_analysis_and_honest_guards(test_client: TestClient) -> None:
    headers = _auth(test_client, "fw_compile@barbarik.ai")
    proj_id = _project(test_client, headers, "ESP32 Sensor Node")

    cir = test_client.post(
        "/api/v1/electronics/circuits",
        headers=headers,
        json={"name": "I2C Node Rev A", "project_id": proj_id},
    )
    assert cir.status_code == 201
    cir_id = cir.json()["id"]

    caps = test_client.get("/api/v1/firmware/capabilities", headers=headers)
    assert caps.status_code == 200
    cjson = caps.json()
    board_ids = {b["id"] for b in cjson["boards"]}
    assert {
        "esp32_devkit",
        "esp32_s3_devkit",
        "esp8266_nodemcu",
        "arduino_uno",
        "arduino_mega2560",
        "arduino_nano_33_ble",
        "stm32f4_blackpill",
        "stm32g4_nucleo",
        "rpi_pico",
        "rp2040_feather",
    }.issubset(board_ids)
    assert "runnable" in cjson["tools"]["gcc"]

    # 1. Create ESP32 Arduino firmware project linked to Step 5 circuit
    fw = test_client.post(
        "/api/v1/firmware/projects",
        headers=headers,
        json={
            "name": "Telemetry Edge Node",
            "board_id": "esp32_devkit",
            "framework": "arduino",
            "project_id": proj_id,
            "circuit_design_id": cir_id,
        },
    )
    assert fw.status_code == 201, fw.text
    fjson = fw.json()
    fw_id = fjson["id"]
    assert fjson["build_logs_json"]["build_status"] in ("passed", "passed_with_warnings")
    assert fjson["build_logs_json"]["target_binary_produced"] is False

    # 2. Inject real C++ syntax error + ESP32 GPIO34 input-only OUTPUT error + GPIO6 flash conflict
    bad_files = list(fjson["files_json"])
    bad_files[0] = {
        **bad_files[0],
        "content": '#include "pins.h"\nvoid setup() { pinMode(34, OUTPUT); pinMode(6, OUTPUT); broken_token_here }\nvoid loop() {}\n',
    }
    upd = test_client.patch(
        f"/api/v1/firmware/projects/{fw_id}",
        headers=headers,
        json={"files_json": bad_files},
    )
    assert upd.status_code == 200

    bad_build = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/build",
        headers=headers,
        json={"strict_target_build": False},
    )
    assert bad_build.status_code == 200
    bjson = bad_build.json()["build_logs_json"]
    assert bjson["build_status"] == "failed"
    rules = {e["rule"] for e in bjson["errors"]}
    assert "UNSAFE_PIN_OUTPUT" in rules
    assert "FLASH_PIN_CONFLICT" in rules
    assert bool(rules & {"CPP_COMPILE_ERROR", "CPP_SYNTAX_ERROR"})

    # 2b. Local deterministic diagnostics endpoint (no AI key needed)
    diag = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/diagnostics",
        headers=headers,
        json={"serial_logs": "Guru Meditation Error: Core  1 panic'ed\nBrownout detector was triggered"},
    )
    assert diag.status_code == 200
    djson = diag.json()
    assert any("Guru Meditation" in s for s in djson["serial_log_analysis"])
    assert any("Brownout" in s for s in djson["serial_log_analysis"])

    # 3. Framework-authentic scaffolding for ESP-IDF & RP2040 Pico SDK & MicroPython
    idf_fw = test_client.post(
        "/api/v1/firmware/projects",
        headers=headers,
        json={"name": "IDF Node", "board_id": "esp32_s3_devkit", "framework": "esp_idf", "project_id": proj_id},
    )
    assert idf_fw.status_code == 201
    idf_paths = {f["path"]: f["content"] for f in idf_fw.json()["files_json"]}
    assert "src/main.c" in idf_paths and "app_main" in idf_paths["src/main.c"]
    assert "CMakeLists.txt" in idf_paths

    pico_fw = test_client.post(
        "/api/v1/firmware/projects",
        headers=headers,
        json={"name": "Pico SDK Node", "board_id": "rpi_pico", "framework": "pico_sdk", "project_id": proj_id},
    )
    assert pico_fw.status_code == 201
    pico_paths = {f["path"]: f["content"] for f in pico_fw.json()["files_json"]}
    assert "stdio_init_all" in pico_paths["src/main.c"]

    py_fw = test_client.post(
        "/api/v1/firmware/projects",
        headers=headers,
        json={
            "name": "Pico MicroPython",
            "board_id": "rpi_pico",
            "framework": "micropython",
            "project_id": proj_id,
        },
    )
    assert py_fw.status_code == 201
    py_id = py_fw.json()["id"]
    py_files = list(py_fw.json()["files_json"])
    py_files[0] = {**py_files[0], "content": "def broken(:\n    pass\n"}
    test_client.patch(f"/api/v1/firmware/projects/{py_id}", headers=headers, json={"files_json": py_files})
    py_bld = test_client.post(f"/api/v1/firmware/projects/{py_id}/build", headers=headers, json={})
    assert py_bld.status_code == 200
    assert py_bld.json()["build_logs_json"]["build_status"] == "failed"
    assert py_bld.json()["build_logs_json"]["errors"][0]["rule"] == "PYTHON_SYNTAX_ERROR"

    # 4. Honest hardware flash & strict cross-compiler guards
    strict_res = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/build",
        headers=headers,
        json={"strict_target_build": True},
    )
    assert strict_res.status_code == 503
    assert strict_res.json()["code"] == "TOOLCHAIN_UNAVAILABLE"

    flash_res = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/flash",
        headers=headers,
        json={"port_name": ""},
    )
    assert flash_res.status_code == 503
    assert flash_res.json()["code"] == "NO_HARDWARE_CONNECTED"


def test_firmware_comms_companion_tinyml_ota_export_and_ai(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _auth(test_client, "fw_full@barbarik.ai")
    proj_id = _project(test_client, headers, "Smart Actuator Hub")

    fw = test_client.post(
        "/api/v1/firmware/projects",
        headers=headers,
        json={"name": "Actuator FW", "board_id": "esp32_s3_devkit", "framework": "arduino", "project_id": proj_id},
    )
    assert fw.status_code == 201
    fw_id = fw.json()["id"]

    # 1. Communication protocols (MQTT, I2C validation, CAN)
    mqtt = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/communication",
        headers=headers,
        json={"protocol": "mqtt", "target": "mqtt://broker.local/telemetry", "payload": "{\"temp\":24.5}"},
    )
    assert mqtt.status_code == 200
    assert mqtt.json()["comm_config_json"]["active_protocol"] == "mqtt"

    bad_i2c = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/communication",
        headers=headers,
        json={"protocol": "i2c", "target": "NOT_HEX", "payload": "00"},
    )
    assert bad_i2c.status_code == 200
    assert bad_i2c.json()["comm_config_json"]["connection_status"] == "invalid_bus_address"

    # 2. Companion App Scaffold (web_serial_ble + python_desktop AST-verified, never deployable=True)
    comp = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/companion-app",
        headers=headers,
        json={"app_platform": "python_desktop", "device_name": "HubZero"},
    )
    assert comp.status_code == 200
    assert comp.json()["companion_app_json"]["deployable"] is False
    assert comp.json()["companion_app_json"]["syntax_checked"] is True
    assert "UNBUILT_SCAFFOLD" in comp.json()["companion_app_json"]["validation_status"]

    # 3. TinyML memory fit check on ESP32-S3 (object detection + PSRAM + snippet)
    tiny = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/tinyml",
        headers=headers,
        json={"task_type": "basic_object_detection", "quantization": "int8", "model_params_k": 120.0},
    )
    assert tiny.status_code == 200
    tjson = tiny.json()["tinyml_config_json"]
    assert tjson["fits_on_mcu"] is True
    assert tjson["acceleration_backend"] == "ESP-NN"
    assert tjson["estimated_latency_ms"] > 0
    assert "tensor_arena" in tjson["cpp_snippet"]

    # 4. Signed OTA Release creation, cryptographic HMAC verification & Device Config
    rel = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/releases",
        headers=headers,
        json={"version": "1.2.0", "changelog": "Added BLE telemetry.", "signing_secret": "secret-ota-key-99"},
    )
    assert rel.status_code == 201, rel.text
    rel_id = rel.json()["id"]
    assert len(rel.json()["artifact_sha256"]) == 64

    verify_ok = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/ota/verify",
        headers=headers,
        json={"release_id": rel_id, "signing_secret": "secret-ota-key-99"},
    )
    assert verify_ok.status_code == 200 and verify_ok.json()["signature_valid"] is True

    verify_bad = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/ota/verify",
        headers=headers,
        json={"release_id": rel_id, "signing_secret": "wrong-secret"},
    )
    assert verify_bad.status_code == 200 and verify_bad.json()["signature_valid"] is False

    dev_cfg = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/ota/device-config",
        headers=headers,
        json={
            "device_id": "hub-node-42",
            "hardware_uid": "AA:BB:CC:11:22:33",
            "current_slot": "ota_1",
            "device_status": "online",
            "device_config": {"telemetry_interval_ms": 250},
        },
    )
    assert dev_cfg.status_code == 200
    assert dev_cfg.json()["ota_manifest_json"]["device_id"] == "hub-node-42"
    assert dev_cfg.json()["ota_manifest_json"]["current_slot"] == "ota_1"

    # 5. Export source file to Project Vault
    exp = test_client.post(
        f"/api/v1/firmware/projects/{fw_id}/export",
        headers=headers,
        json={"format": "source_file", "file_path": "src/main.cpp", "save_to_project": True},
    )
    assert exp.status_code == 200
    assert exp.json()["original_filename"].endswith(".cpp")

    # 6. AI Code Generation & Debug (unconfigured guard + mocked Gemini with file extraction)
    old_key = get_settings().GEMINI_API_KEY
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    ai_no_key = test_client.post(
        "/api/v1/firmware/ai/generate",
        headers=headers,
        json={"board_id": "esp32_devkit", "target_kind": "ble_app", "requirements": "BLE GATT telemetry service."},
    )
    assert ai_no_key.status_code == 503
    assert ai_no_key.json()["code"] == "AI_NOT_CONFIGURED"

    async def fake_post(self, url, json=None, headers=None, **kwargs):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": "```cpp:src/ble_service.cpp\n// Non-blocking BLE GATT setup on GPIO21/22\nvoid initBle() {}\n```\nDependencies: NimBLE-Arduino"
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {"totalTokenCount": 55},
            },
            request=httpx.Request("POST", str(url)),
        )

    monkeypatch.setenv("GEMINI_API_KEY", "test-fw-key-0000000")
    get_settings.cache_clear()
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    ai_gen = test_client.post(
        "/api/v1/firmware/ai/generate",
        headers=headers,
        json={"project_id": proj_id, "board_id": "esp32_devkit", "target_kind": "ble_app", "requirements": "BLE GATT service."},
    )
    assert ai_gen.status_code == 200 and "BLE" in ai_gen.json()["generated"]
    assert ai_gen.json()["suggested_files"][0]["path"] == "src/ble_service.cpp"

    ai_dbg = test_client.post(
        "/api/v1/firmware/ai/debug",
        headers=headers,
        json={"firmware_project_id": fw_id, "serial_logs": "Guru Meditation Error: Core 1 panic'ed"},
    )
    assert ai_dbg.status_code == 200

    if old_key:
        monkeypatch.setenv("GEMINI_API_KEY", old_key)
    get_settings.cache_clear()
