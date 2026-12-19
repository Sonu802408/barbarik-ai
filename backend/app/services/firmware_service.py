import ast
import hashlib
import hmac
import json
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ServiceUnavailableError, ValidationError
from app.db.base import utc_now
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import get_ai_provider
from app.integrations.storage.base import classify_extension
from app.integrations.storage.local import get_storage_backend
from app.models.electronics import CircuitDesign
from app.models.file import ProjectFile
from app.models.firmware import FirmwareProject, FirmwareRelease
from app.models.user import User
from app.schemas.file import ProjectFileOut
from app.schemas.firmware import (
    CompanionAppGenerateRequest,
    FirmwareAiDebugRequest,
    FirmwareAiGenerateRequest,
    FirmwareBuildRequest,
    FirmwareCommTestRequest,
    FirmwareDeviceConfigRequest,
    FirmwareFlashRequest,
    FirmwareListResponse,
    FirmwareLocalDiagnosticsRequest,
    FirmwareOtaVerifyRequest,
    FirmwareProjectCreate,
    FirmwareProjectOut,
    FirmwareProjectUpdate,
    FirmwareReleaseCreate,
    FirmwareReleaseOut,
    TinyMLConfigureRequest,
)
from app.services.firmware_toolchain_service import (
    BOARD_DEFINITIONS,
    attempt_hardware_flash,
    diagnose_firmware_local,
    list_real_serial_ports,
    probe_toolchains,
    scaffold_project_files,
    validate_and_compile,
)
from app.services.project_context_service import ProjectContextService
from app.services.project_service import ProjectService


class FirmwareService:
    """Service layer for Step 7 Firmware, Embedded Communication, Companion Apps, TinyML, OTA & AI Debug."""

    @staticmethod
    def get_capabilities() -> Dict[str, Any]:
        return probe_toolchains()

    @staticmethod
    def _require_ai_provider():
        provider = get_ai_provider()
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Set AI_PROVIDER=gemini, GEMINI_API_KEY, and optionally AI_MODEL in backend/.env.",
                code="AI_NOT_CONFIGURED",
            )
        return provider

    @staticmethod
    def get_owned_firmware(db: Session, fw_id: str, user: User) -> FirmwareProject:
        rec = db.scalar(select(FirmwareProject).where(FirmwareProject.id == fw_id))
        if not rec:
            raise NotFoundError("Firmware project", fw_id)
        if rec.user_id != user.id:
            raise ForbiddenError("You do not have access to this firmware project.")
        return rec

    @staticmethod
    def list_projects(db: Session, user: User, project_id: Optional[str] = None) -> FirmwareListResponse:
        stmt = select(FirmwareProject).where(FirmwareProject.user_id == user.id)
        if project_id:
            stmt = stmt.where(FirmwareProject.project_id == project_id)
        stmt = stmt.order_by(FirmwareProject.updated_at.desc())
        rows = list(db.scalars(stmt).all())
        return FirmwareListResponse(items=[FirmwareProjectOut.model_validate(r) for r in rows], total=len(rows))

    @staticmethod
    def create_project(db: Session, user: User, payload: FirmwareProjectCreate) -> FirmwareProjectOut:
        if payload.board_id not in BOARD_DEFINITIONS:
            raise ValidationError(f"Unsupported board '{payload.board_id}'.")
        if payload.project_id:
            ProjectService.get_owned_project(db, payload.project_id, user)
        circuit_doc: Optional[Dict[str, Any]] = None
        if payload.circuit_design_id:
            cir = db.scalar(select(CircuitDesign).where(CircuitDesign.id == payload.circuit_design_id))
            if not cir:
                raise NotFoundError("Circuit design", payload.circuit_design_id)
            if cir.user_id != user.id:
                raise ForbiddenError("You do not have access to this circuit design.")
            circuit_doc = cir.schematic_json

        files = scaffold_project_files(payload.name.strip(), payload.board_id, payload.framework, circuit_doc)
        board = BOARD_DEFINITIONS[payload.board_id]
        build_res = validate_and_compile(payload.board_id, payload.framework, files, strict_target_build=False)

        rec = FirmwareProject(
            user_id=user.id,
            project_id=payload.project_id,
            circuit_design_id=payload.circuit_design_id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            board_id=payload.board_id,
            framework=payload.framework,
            version=payload.version,
            port_name="",
            files_json=files,
            settings_json={
                "baud_rate": 115200,
                "flash_kb": board["flash_kb"],
                "sram_kb": board["sram_kb"],
                "logic_v": board["logic_v"],
                "ota_enabled": "esp32" in payload.board_id or "esp8266" in payload.board_id,
                "pin_mapping": board["default_pins"],
            },
            build_logs_json=build_res,
            comm_config_json={
                "active_protocol": "usb_serial",
                "connection_status": "disconnected",
                "supported_protocols": board["protocols"],
                "logs": [],
            },
            ota_manifest_json={
                "device_id": f"{payload.board_id}-001",
                "hardware_uid": "UNPROVISIONED",
                "current_slot": "ota_0",
                "device_status": "unprovisioned",
                "rollout_channel": "dev",
                "device_config": {"telemetry_interval_ms": 1000, "ota_auto_verify": True},
                "update_logs": [],
            },
        )
        db.add(rec)
        db.flush()
        if rec.project_id:
            ProjectService._record_history(
                db=db,
                project_id=rec.project_id,
                actor_id=user.id,
                event_type="firmware_created",
                module_name="firmware_embedded",
                summary=f"Initialized firmware '{rec.name}' for {board['name']} ({rec.framework}).",
                payload={"firmware_id": rec.id, "board_id": rec.board_id},
            )
        db.commit()
        db.refresh(rec)
        return FirmwareProjectOut.model_validate(rec)

    @staticmethod
    def update_project(db: Session, user: User, fw_id: str, payload: FirmwareProjectUpdate) -> FirmwareProjectOut:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        if payload.name is not None:
            rec.name = payload.name.strip()
        if payload.description is not None:
            rec.description = payload.description.strip()
        if payload.board_id is not None:
            if payload.board_id not in BOARD_DEFINITIONS:
                raise ValidationError(f"Unsupported board '{payload.board_id}'.")
            rec.board_id = payload.board_id
            board = BOARD_DEFINITIONS[payload.board_id]
            settings = dict(rec.settings_json or {})
            settings["flash_kb"] = board["flash_kb"]
            settings["sram_kb"] = board["sram_kb"]
            settings["logic_v"] = board["logic_v"]
            settings["pin_mapping"] = board["default_pins"]
            rec.settings_json = settings
            comm = dict(rec.comm_config_json or {})
            comm["supported_protocols"] = board["protocols"]
            rec.comm_config_json = comm
        if payload.framework is not None:
            rec.framework = payload.framework
        if payload.version is not None:
            rec.version = payload.version.strip()
        if payload.port_name is not None:
            rec.port_name = payload.port_name.strip()
        if payload.files_json is not None:
            rec.files_json = payload.files_json
        if payload.settings_json is not None:
            rec.settings_json = payload.settings_json
        if payload.comm_config_json is not None:
            rec.comm_config_json = payload.comm_config_json
        rec.updated_at = utc_now()
        db.commit()
        db.refresh(rec)
        return FirmwareProjectOut.model_validate(rec)

    @staticmethod
    def delete_project(db: Session, user: User, fw_id: str) -> None:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        db.delete(rec)
        db.commit()

    @staticmethod
    def build_and_validate(db: Session, user: User, fw_id: str, payload: FirmwareBuildRequest) -> FirmwareProjectOut:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        build_res = validate_and_compile(
            board_id=rec.board_id,
            framework=rec.framework,
            files=rec.files_json or [],
            strict_target_build=payload.strict_target_build,
        )
        rec.build_logs_json = build_res
        rec.updated_at = utc_now()
        if rec.project_id:
            ProjectService._record_history(
                db=db,
                project_id=rec.project_id,
                actor_id=user.id,
                event_type="firmware_validated",
                module_name="firmware_embedded",
                summary=f"Compiled/checked firmware '{rec.name}': {build_res['build_status']}.",
                payload={"firmware_id": rec.id, "compiler": build_res["compiler_used"]},
            )
        db.commit()
        db.refresh(rec)
        return FirmwareProjectOut.model_validate(rec)

    @staticmethod
    def flash_device(db: Session, user: User, fw_id: str, payload: FirmwareFlashRequest) -> None:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        attempt_hardware_flash(rec.board_id, payload.port_name or rec.port_name or None)

    @staticmethod
    def configure_or_test_comm(
        db: Session, user: User, fw_id: str, payload: FirmwareCommTestRequest
    ) -> FirmwareProjectOut:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        board = BOARD_DEFINITIONS.get(rec.board_id, BOARD_DEFINITIONS["esp32_devkit"])
        supported = payload.protocol in board["protocols"]
        real_ports = list_real_serial_ports()
        pins = board.get("default_pins", {})

        pin_map_by_proto = {
            "usb_serial": {"port": rec.port_name or "USB-CDC", "baud": rec.settings_json.get("baud_rate", 115200)},
            "uart": {"tx_pin": pins.get("uart_tx"), "rx_pin": pins.get("uart_rx"), "baud": rec.settings_json.get("baud_rate", 115200)},
            "i2c": {"sda_pin": pins.get("i2c_sda"), "scl_pin": pins.get("i2c_scl"), "clock_hz": 400000},
            "spi": {"mosi_pin": pins.get("spi_mosi"), "miso_pin": pins.get("spi_miso"), "sck_pin": pins.get("spi_sck"), "cs_pin": pins.get("spi_cs")},
            "ble": {"mtu": 247, "service_uuid": "4fafc201-1fb5-459e-8fcc-c5c9c331914b"},
            "wifi": {"band": "2.4GHz", "mode": "STA"},
            "mqtt": {"transport": "TLS/TCP", "qos": 1},
            "http": {"method": "POST", "content_type": "application/json"},
            "websocket": {"framing": "text/json", "heartbeat_ms": 15000},
            "can": {"can_tx": pins.get("can_tx"), "can_rx": pins.get("can_rx"), "bitrate_kbps": 500},
        }

        comm = dict(rec.comm_config_json or {})
        logs: List[Dict[str, Any]] = list(comm.get("logs") or [])
        now_iso = utc_now().isoformat()

        if not supported:
            conn_status = "unsupported_on_board"
            note = f"Protocol '{payload.protocol}' is NOT natively supported on {board['name']} (requires external transceiver/bridge)."
        elif payload.protocol == "i2c" and payload.target and not re.match(r"^0x[0-7][0-9a-fA-F]$", payload.target.strip()):
            conn_status = "invalid_bus_address"
            note = f"I2C target '{payload.target}' is not a valid 7-bit address (expected 0x08..0x77)."
        elif payload.protocol in ("usb_serial", "uart") and not real_ports:
            conn_status = "no_physical_port"
            note = "No USB/UART COM port detected on host OS; staged serial monitor settings only (not connected to live hardware)."
        elif payload.protocol in ("ble", "i2c", "spi", "can"):
            conn_status = "bus_profile_staged"
            note = (
                f"Prepared {payload.protocol.upper()} peripheral profile on {board['name']} "
                f"({json.dumps(pin_map_by_proto[payload.protocol])}, {len(payload.payload)} B payload) — requires flashed MCU."
            )
        else:
            conn_status = "protocol_configured"
            note = f"Staged {payload.protocol.upper()} endpoint '{payload.target or 'default'}' with payload '{payload.payload[:80]}'."

        logs.insert(
            0,
            {
                "timestamp": now_iso,
                "protocol": payload.protocol,
                "status": conn_status,
                "supported_on_board": supported,
                "target": payload.target,
                "pin_profile": pin_map_by_proto.get(payload.protocol, {}),
                "message": note,
            },
        )
        comm["active_protocol"] = payload.protocol
        comm["connection_status"] = conn_status
        comm["supported_protocols"] = board["protocols"]
        comm["pin_profile"] = pin_map_by_proto.get(payload.protocol, {})
        comm["logs"] = logs[:30]
        rec.comm_config_json = comm
        rec.updated_at = utc_now()
        db.commit()
        db.refresh(rec)
        return FirmwareProjectOut.model_validate(rec)

    @staticmethod
    def generate_companion_app(
        db: Session, user: User, fw_id: str, payload: CompanionAppGenerateRequest
    ) -> FirmwareProjectOut:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        board = BOARD_DEFINITIONS.get(rec.board_id, BOARD_DEFINITIONS["esp32_devkit"])
        feats = ", ".join(payload.features)
        syntax_verified = False

        if payload.app_platform == "python_desktop":
            code = (
                f'"""BARBARIK Desktop Companion Scaffold for {payload.device_name} ({board["name"]}) — UNBUILT/UNTESTED"""\n'
                f"# Features: {feats}\n"
                "import json\n"
                "import tkinter as tk\n"
                "from tkinter import ttk\n\n"
                "class GadgetCompanionApp:\n"
                "    def __init__(self, root):\n"
                "        self.root = root\n"
                f"        self.root.title('{payload.device_name} Companion Console')\n"
                "        self.connected = False\n"
                "        self.samples = []\n"
                "        self._build_ui()\n\n"
                "    def _build_ui(self):\n"
                "        top = ttk.Frame(self.root, padding=10)\n"
                "        top.pack(fill='both', expand=True)\n"
                "        self.status_lbl = ttk.Label(top, text='Status: Disconnected (Pair USB Serial / BLE)')\n"
                "        self.status_lbl.pack(anchor='w')\n"
                "        ttk.Button(top, text='Pair Device', command=self.toggle_pair).pack(anchor='w', pady=4)\n"
                "        ttk.Button(top, text='Send Ping Command', command=lambda: self.send_cmd({'cmd': 'PING'})).pack(anchor='w')\n"
                "        ttk.Button(top, text='Check OTA Update', command=self.trigger_ota).pack(anchor='w', pady=4)\n"
                "        self.log_box = tk.Text(top, height=10, width=64)\n"
                "        self.log_box.pack(fill='both', expand=True, pady=6)\n\n"
                "    def toggle_pair(self):\n"
                "        self.connected = not self.connected\n"
                "        self.status_lbl.config(text='Status: Paired (Scaffold)' if self.connected else 'Status: Disconnected')\n\n"
                "    def send_cmd(self, cmd):\n"
                "        self.log_box.insert('end', 'TX -> ' + json.dumps(cmd) + '\\n')\n\n"
                "    def trigger_ota(self):\n"
                "        self.log_box.insert('end', '[OTA] Verify SHA-256 & HMAC signature before flashing.\\n')\n\n"
                "if __name__ == '__main__':\n"
                "    app_root = tk.Tk()\n"
                "    GadgetCompanionApp(app_root)\n"
                "    app_root.mainloop()\n"
            )
            ast.parse(code)
            syntax_verified = True
            entry_file = "companion_desktop.py"
        elif payload.app_platform == "react_native_expo":
            code = (
                f"// BARBARIK Mobile Companion Scaffold for {payload.device_name} ({board['name']})\n"
                f"// Features: {feats}\n"
                "// Requires Expo dev build + react-native-ble-plx before deployment.\n"
                "import React, { useState } from 'react';\n"
                "import { View, Text, Pressable, TextInput, ScrollView } from 'react-native';\n\n"
                "export function GadgetDashboardScreen() {\n"
                "  const [paired, setPaired] = useState(false);\n"
                "  const [telemetry, setTelemetry] = useState<number[]>([]);\n"
                "  const [intervalMs, setIntervalMs] = useState('1000');\n"
                "  const [alerts, setAlerts] = useState<string[]>(['Scaffold ready — pair via BLE']);\n\n"
                "  const sendCommand = (cmd: string) => {\n"
                "    setAlerts((prev) => [`Sent command: ${cmd}`, ...prev.slice(0, 9)]);\n"
                "  };\n\n"
                "  return (\n"
                "    <ScrollView style={{ flex: 1, padding: 16, backgroundColor: '#090d16' }}>\n"
                f"      <Text style={{ color: '#fff', fontSize: 18 }}>{payload.device_name} Mobile Console</Text>\n"
                "      <Text style={{ color: '#94a3b8' }}>Pairing: {paired ? 'Connected' : 'Disconnected'}</Text>\n"
                "      <Pressable onPress={() => setPaired(!paired)}><Text style={{ color: '#f59e0b' }}>Toggle BLE Pair</Text></Pressable>\n"
                "      <TextInput value={intervalMs} onChangeText={setIntervalMs} placeholder='Telemetry ms' />\n"
                "      <Pressable onPress={() => sendCommand('CAL_ZERO')}><Text style={{ color: '#38bdf8' }}>Run Calibration</Text></Pressable>\n"
                "      <Pressable onPress={() => sendCommand('CHECK_OTA')}><Text style={{ color: '#34d399' }}>Trigger OTA Verification</Text></Pressable>\n"
                "    </ScrollView>\n"
                "  );\n"
                "}\n"
            )
            entry_file = "GadgetDashboardScreen.tsx"
        else:
            code = (
                f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
                f"<title>{payload.device_name} Companion Console</title>"
                "<style>body{font-family:system-ui,sans-serif;background:#090d16;color:#e2e8f0;margin:0;padding:24px}"
                ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px;margin-top:16px}"
                ".card{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:16px}"
                "button{background:#f59e0b;color:#090d16;border:none;border-radius:8px;padding:8px 12px;font-weight:600;cursor:pointer;margin-right:8px}"
                "canvas{width:100%;height:120px;background:#030712;border-radius:8px}</style></head><body>"
                f"<h1>{payload.device_name} Companion Console</h1>"
                f"<p>Board: {board['name']} | Features: {feats} | Status: <strong id='conn'>Disconnected</strong></p>"
                "<div><button onclick='pairSerial()'>Pair USB Serial</button><button onclick='pairBle()'>Pair Web BLE</button>"
                "<button onclick='sendCmd(\"STATUS\")'>Remote Command: STATUS</button><button onclick='checkOta()'>Verify OTA</button></div>"
                "<div class='grid'>"
                "<div class='card'><h3>Sensor Monitoring & Visualization</h3><canvas id='chart' width='300' height='120'></canvas></div>"
                "<div class='card'><h3>Device Configuration</h3><label>Interval (ms): <input id='cfgMs' value='1000'/></label>"
                "<button onclick='sendCmd(\"CFG:\" + document.getElementById(\"cfgMs\").value)'>Apply Config</button></div>"
                "<div class='card'><h3>Notifications & Logs</h3><pre id='log'></pre></div></div>"
                "<script>"
                "const log=(m)=>{document.getElementById('log').textContent=m+'\\n'+document.getElementById('log').textContent;};"
                "async function pairSerial(){if(!navigator.serial)return log('Web Serial unsupported');await navigator.serial.requestPort();document.getElementById('conn').textContent='Serial Paired';log('Serial port selected');}"
                "async function pairBle(){if(!navigator.bluetooth)return log('Web BLE unsupported');await navigator.bluetooth.requestDevice({acceptAllDevices:true});document.getElementById('conn').textContent='BLE Paired';log('BLE device selected');}"
                "function sendCmd(c){log('TX Command -> '+c);}"
                "function checkOta(){log('OTA check: Verify SHA-256 & HMAC-SHA256 signature before applying.');}"
                "</script></body></html>"
            )
            entry_file = "companion_dashboard.html"

        rec.companion_app_json = {
            "platform": payload.app_platform,
            "device_name": payload.device_name,
            "features": payload.features,
            "entry_file": entry_file,
            "code": code,
            "syntax_checked": syntax_verified,
            "deployable": False,
            "validation_status": "UNBUILT_SCAFFOLD — Generated scaffold only; NOT compiled, bundled, or tested on target iOS/Android/Desktop hardware.",
            "generated_at": utc_now().isoformat(),
        }
        rec.updated_at = utc_now()
        db.commit()
        db.refresh(rec)
        return FirmwareProjectOut.model_validate(rec)

    @staticmethod
    def configure_tinyml(
        db: Session, user: User, fw_id: str, payload: TinyMLConfigureRequest
    ) -> FirmwareProjectOut:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        board = BOARD_DEFINITIONS.get(rec.board_id, BOARD_DEFINITIONS["esp32_devkit"])
        bytes_per_param = 1 if payload.quantization == "int8" else 2 if payload.quantization == "float16" else 4
        weights_kb = round(payload.model_params_k * bytes_per_param * 1.15, 2)
        arena_kb = round(max(8.0, (payload.input_features * 0.25 + payload.model_params_k * 0.45) * (1 if payload.quantization == "int8" else 2)), 2)
        runtime_kb = 42.0 if "arm" in board["mcu"].lower() or "esp32" in board["id"] else 28.0
        total_ram_needed_kb = round(arena_kb + runtime_kb, 2)
        total_flash_needed_kb = round(weights_kb + 180.0, 2)
        psram_kb = int(board.get("psram_kb", 0))
        available_ram_kb = board["sram_kb"] + (psram_kb if payload.task_type == "basic_object_detection" and psram_kb > 0 else 0)
        fits_ram = total_ram_needed_kb <= available_ram_kb * 0.65
        fits_flash = total_flash_needed_kb <= board["flash_kb"] * 0.75

        accel = "ESP-NN" if "esp32" in board["id"] else "CMSIS-NN" if "ARM Cortex" in board["mcu"] else "Reference Kernel"
        clock_mhz = max(16, int(board.get("clock_mhz", 100)))
        ops_factor = 4.0 if accel in ("ESP-NN", "CMSIS-NN") and payload.quantization == "int8" else 1.0
        est_latency_ms = round(max(0.5, (payload.model_params_k * 2.2) / (clock_mhz / 100.0 * ops_factor)), 2)

        hw_req_map = {
            "sensor_classification": "I2C/SPI/ADC sensor front-end with deterministic DMA or timer sampling.",
            "basic_object_detection": "DVP/SPI Camera (e.g. OV2640) + >=2 MB PSRAM recommended for RGB565 frame buffers.",
            "voice_commands": "I2S / PDM digital microphone @ 16 kHz + ring buffer + FFT/MFCC preprocessor.",
            "gesture_recognition": "6-axis IMU (Accel + Gyro) @ 50-200 Hz over SPI/I2C with FIFO interrupt.",
            "anomaly_detection": "High-rate accelerometer or current/thermal ADC with sliding window RMS/FFT features.",
        }

        cpp_snippet = (
            f"// TFLite Micro Inference Integration ({payload.task_type} / {payload.quantization.upper()})\n"
            '#include "tensorflow/lite/micro/micro_interpreter.h"\n'
            '#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"\n'
            f"constexpr int kTensorArenaSize = {int(arena_kb)} * 1024;\n"
            "alignas(16) static uint8_t tensor_arena[kTensorArenaSize];\n"
            f"// Target: {board['name']} | Backend: {accel} | Est. Latency: ~{est_latency_ms} ms\n"
        )

        rec.tinyml_config_json = {
            "task_type": payload.task_type,
            "quantization": payload.quantization,
            "input_features": payload.input_features,
            "num_classes": payload.num_classes,
            "sample_rate_hz": payload.sample_rate_hz,
            "model_params_k": payload.model_params_k,
            "estimated_weights_flash_kb": weights_kb,
            "estimated_tensor_arena_ram_kb": arena_kb,
            "tflite_micro_runtime_ram_kb": runtime_kb,
            "total_estimated_ram_kb": total_ram_needed_kb,
            "total_estimated_flash_kb": total_flash_needed_kb,
            "board_sram_kb": board["sram_kb"],
            "board_psram_kb": psram_kb,
            "board_flash_kb": board["flash_kb"],
            "fits_on_mcu": fits_ram and fits_flash,
            "estimated_latency_ms": est_latency_ms,
            "hardware_requirements": hw_req_map.get(payload.task_type, "Standard MCU ADC/I2C peripheral."),
            "cpp_snippet": cpp_snippet,
            "status_note": (
                "Fits within conservative 65% SRAM / 75% Flash budget (estimate only)."
                if fits_ram and fits_flash
                else f"EXCEEDS target {board['name']} memory headroom; switch to INT8 quantization, reduce model_params_k, or upgrade MCU."
            ),
            "acceleration_backend": accel,
        }
        rec.updated_at = utc_now()
        db.commit()
        db.refresh(rec)
        return FirmwareProjectOut.model_validate(rec)

    @staticmethod
    def create_release(
        db: Session, user: User, fw_id: str, payload: FirmwareReleaseCreate
    ) -> FirmwareReleaseOut:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        build_res = validate_and_compile(rec.board_id, rec.framework, rec.files_json or [], strict_target_build=False)
        if build_res["build_status"] == "failed":
            raise ValidationError(
                "Cannot cut signed OTA release while firmware build/syntax checks have errors.",
                details={"errors": build_res["errors"]},
            )
        canonical_bundle = json.dumps(
            {"board": rec.board_id, "framework": rec.framework, "version": payload.version, "files": rec.files_json},
            sort_keys=True,
        ).encode("utf-8")
        sha256_hex = hashlib.sha256(canonical_bundle).hexdigest()
        sig_hex = hmac.new(payload.signing_secret.encode("utf-8"), sha256_hex.encode("utf-8"), hashlib.sha256).hexdigest()

        existing_ota = dict(rec.ota_manifest_json or {})
        update_logs = list(existing_ota.get("update_logs") or [])
        update_logs.insert(
            0,
            {
                "timestamp": utc_now().isoformat(),
                "event": "release_created",
                "version": payload.version.strip(),
                "sha256_prefix": sha256_hex[:16],
                "message": f"Signed OTA release v{payload.version.strip()} created.",
            },
        )

        mem = build_res["memory_usage"]
        manifest = {
            **existing_ota,
            "version": payload.version.strip(),
            "board_id": rec.board_id,
            "framework": rec.framework,
            "sha256": sha256_hex,
            "hmac_sha256_signature": sig_hex,
            "target_binary_produced": build_res["target_binary_produced"],
            "device_id": existing_ota.get("device_id") or f"{rec.board_id}-001",
            "hardware_uid": existing_ota.get("hardware_uid") or "UNPROVISIONED",
            "current_slot": existing_ota.get("current_slot") or "ota_0",
            "device_status": existing_ota.get("device_status") or "staged",
            "rollout_channel": existing_ota.get("rollout_channel") or "dev",
            "device_config": existing_ota.get("device_config") or {"telemetry_interval_ms": 1000, "ota_auto_verify": True},
            "update_logs": update_logs[:30],
            "recovery_instructions": [
                "Verify HMAC-SHA256 signature and artifact SHA-256 on device before marking bootloader slot valid.",
                "If newly booted partition fails watchdog check within 30s, roll back to previous OTA slot.",
                "For unbootable devices, hold BOOT/BOOT0 button, reset over USB, and flash verified factory image.",
            ],
        }
        rel = FirmwareRelease(
            firmware_project_id=rec.id,
            user_id=user.id,
            version=payload.version.strip(),
            changelog=payload.changelog.strip(),
            build_status=build_res["build_status"],
            target_binary_produced=build_res["target_binary_produced"],
            artifact_sha256=sha256_hex,
            hmac_signature=sig_hex,
            estimated_flash_bytes=int(mem["estimated_flash_bytes"]),
            estimated_ram_bytes=int(mem["estimated_ram_bytes"]),
            manifest_json=manifest,
        )
        db.add(rel)
        rec.version = payload.version.strip()
        rec.ota_manifest_json = manifest
        rec.updated_at = utc_now()
        db.commit()
        db.refresh(rel)
        return FirmwareReleaseOut.model_validate(rel)

    @staticmethod
    def list_releases(db: Session, user: User, fw_id: str) -> List[FirmwareReleaseOut]:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        rows = list(
            db.scalars(
                select(FirmwareRelease)
                .where(FirmwareRelease.firmware_project_id == rec.id, FirmwareRelease.user_id == user.id)
                .order_by(FirmwareRelease.created_at.desc())
            ).all()
        )
        return [FirmwareReleaseOut.model_validate(r) for r in rows]

    @staticmethod
    def verify_ota_release(db: Session, user: User, fw_id: str, payload: FirmwareOtaVerifyRequest) -> Dict[str, Any]:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        rel = db.scalar(select(FirmwareRelease).where(FirmwareRelease.id == payload.release_id, FirmwareRelease.firmware_project_id == rec.id))
        if not rel:
            raise NotFoundError("Firmware release", payload.release_id)
        expected = hmac.new(
            payload.signing_secret.encode("utf-8"),
            rel.artifact_sha256.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        valid = hmac.compare_digest(expected, rel.hmac_signature)
        status_label = "AUTHENTICATED_READY_FOR_OTA" if valid else "SIGNATURE_VERIFICATION_FAILED"

        ota = dict(rec.ota_manifest_json or {})
        update_logs = list(ota.get("update_logs") or [])
        update_logs.insert(
            0,
            {
                "timestamp": utc_now().isoformat(),
                "event": "ota_signature_verify",
                "version": rel.version,
                "valid": valid,
                "message": f"HMAC verification for v{rel.version}: {status_label}",
            },
        )
        ota["update_logs"] = update_logs[:30]
        rec.ota_manifest_json = ota
        rec.updated_at = utc_now()
        db.commit()

        return {
            "release_id": rel.id,
            "version": rel.version,
            "signature_valid": valid,
            "sha256": rel.artifact_sha256,
            "status": status_label,
        }

    @staticmethod
    def update_ota_device_config(
        db: Session, user: User, fw_id: str, payload: FirmwareDeviceConfigRequest
    ) -> FirmwareProjectOut:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        ota = dict(rec.ota_manifest_json or {})
        if payload.device_id is not None:
            ota["device_id"] = payload.device_id.strip()
        if payload.hardware_uid is not None:
            ota["hardware_uid"] = payload.hardware_uid.strip()
        if payload.current_slot is not None:
            ota["current_slot"] = payload.current_slot
        if payload.device_status is not None:
            ota["device_status"] = payload.device_status
        if payload.rollout_channel is not None:
            ota["rollout_channel"] = payload.rollout_channel
        if payload.device_config is not None:
            ota["device_config"] = payload.device_config
        update_logs = list(ota.get("update_logs") or [])
        update_logs.insert(
            0,
            {
                "timestamp": utc_now().isoformat(),
                "event": "device_config_updated",
                "version": rec.version,
                "message": payload.log_message or f"Updated device '{ota.get('device_id', 'device')}' ({ota.get('device_status', 'staged')}) slot={ota.get('current_slot', 'ota_0')}.",
            },
        )
        ota["update_logs"] = update_logs[:30]
        rec.ota_manifest_json = ota
        rec.updated_at = utc_now()
        db.commit()
        db.refresh(rec)
        return FirmwareProjectOut.model_validate(rec)

    @staticmethod
    def run_local_diagnostics(
        db: Session, user: User, fw_id: str, payload: FirmwareLocalDiagnosticsRequest
    ) -> Dict[str, Any]:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        return diagnose_firmware_local(
            board_id=rec.board_id,
            framework=rec.framework,
            files=rec.files_json or [],
            build_logs=rec.build_logs_json or {},
            serial_logs=payload.serial_logs,
            compiler_errors=payload.compiler_errors,
        )

    @staticmethod
    async def ai_generate(db: Session, user: User, payload: FirmwareAiGenerateRequest) -> Dict[str, Any]:
        provider = FirmwareService._require_ai_provider()
        board = BOARD_DEFINITIONS.get(payload.board_id, BOARD_DEFINITIONS["esp32_devkit"])
        ctx = ProjectContextService.build_project_context_block(
            db=db,
            user=user,
            project_id=payload.project_id,
            query=payload.requirements,
        )
        prompt = (
            f"Target Board: {board['name']} ({board['mcu']}, logic={board['logic_v']}V, SRAM={board['sram_kb']}KB)\n"
            f"Default Pins: {json.dumps(board['default_pins'])}\n"
            f"Restricted/Input-Only Pins: input_only={board['input_only_pins']}, flash={board['restricted_flash_pins']}\n"
            f"Framework: {payload.framework}\n"
            f"Target Code Kind: {payload.target_kind}\n"
            f"Project Context:\n{ctx}\n\n"
            f"Requirements:\n{payload.requirements}\n\n"
            "Provide:\n"
            "1. Complete source file(s) with non-blocking embedded timing and clean pin definitions (use fenced code blocks labeled with file paths like ```cpp:src/main.cpp or ```python:main.py)\n"
            "2. Explanations of architecture & state flow\n"
            "3. Required libraries/dependencies (e.g. lib_deps)\n"
            "4. Explicit pin mapping table avoiding restricted/input-only pins\n"
            "5. Build & flash instructions matching the chosen framework.\n"
        )
        resp = await provider.generate(
            AIRequest(
                prompt=prompt,
                system_prompt=(
                    "You are BARBARIK AI Embedded Firmware Architect. Write safe, memory-conscious, non-blocking embedded firmware "
                    "and never claim code was hardware-tested."
                ),
                temperature=0.25,
                max_tokens=2800,
            )
        )
        suggested_files: List[Dict[str, str]] = []
        for idx, match in enumerate(re.finditer(r"```([A-Za-z0-9_+.-]+)(?::([^\n`]+))?\n(.*?)```", resp.content, flags=re.DOTALL)):
            lang_raw = match.group(1).lower()
            explicit_path = (match.group(2) or "").strip()
            code_body = match.group(3).strip()
            if not code_body:
                continue
            if lang_raw in ("bash", "sh", "powershell", "ini", "json") and not explicit_path:
                continue
            ext = "py" if "py" in lang_raw else "c" if lang_raw == "c" else "cpp"
            default_name = f"src/ai_generated_{idx + 1}.{ext}" if idx > 0 else ("main.py" if ext == "py" else f"src/main.{ext}")
            suggested_files.append(
                {
                    "path": explicit_path or default_name,
                    "language": "python" if ext == "py" else "c" if ext == "c" else "cpp",
                    "content": code_body + "\n",
                }
            )
        return {
            "generated": resp.content,
            "provider": resp.provider,
            "model": resp.model,
            "board": board["name"],
            "suggested_files": suggested_files,
        }

    @staticmethod
    async def ai_debug(db: Session, user: User, payload: FirmwareAiDebugRequest) -> Dict[str, Any]:
        provider = FirmwareService._require_ai_provider()
        fw_context = ""
        if payload.firmware_project_id:
            rec = FirmwareService.get_owned_firmware(db, payload.firmware_project_id, user)
            board = BOARD_DEFINITIONS.get(rec.board_id, BOARD_DEFINITIONS["esp32_devkit"])
            fw_context = json.dumps(
                {
                    "board": board["name"],
                    "framework": rec.framework,
                    "latest_build_logs": rec.build_logs_json,
                    "files": [{"path": f.get("path"), "content": str(f.get("content", ""))[:2000]} for f in (rec.files_json or [])],
                },
                indent=2,
            )
        prompt = (
            f"Firmware Context:\n{fw_context or 'None'}\n\n"
            f"Compiler Errors:\n{payload.compiler_errors or 'None'}\n\n"
            f"Serial Monitor Logs:\n{payload.serial_logs or 'None'}\n\n"
            f"Engineer Question:\n{payload.question}\n"
        )
        resp = await provider.generate(
            AIRequest(
                prompt=prompt,
                system_prompt="You are BARBARIK AI Firmware Diagnostics Engineer. Diagnose bugs, unsafe pins, memory/power risks, and compiler errors.",
                temperature=0.2,
            )
        )
        return {"diagnosis": resp.content, "provider": resp.provider, "model": resp.model}

    @staticmethod
    def export_artifact(
        db: Session,
        user: User,
        fw_id: str,
        fmt: str,
        file_path: Optional[str] = None,
        save_to_project: bool = False,
    ) -> Tuple[bytes, str, str, Optional[ProjectFileOut]]:
        rec = FirmwareService.get_owned_firmware(db, fw_id, user)
        slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in rec.name).strip("_") or "firmware"
        files = rec.files_json or []

        if fmt == "ota_manifest":
            data = json.dumps(rec.ota_manifest_json or {"note": "Create a release first."}, indent=2).encode("utf-8")
            media, filename = "application/json", f"{slug}_ota_manifest.json"
        elif fmt == "companion_bundle":
            comp = rec.companion_app_json or {}
            entry = str(comp.get("entry_file") or f"{slug}_companion.html")
            data = str(comp.get("code") or "<!-- Generate companion app first -->").encode("utf-8")
            media, filename = "text/plain", entry
        elif fmt == "platformio_ini":
            ini = next((f for f in files if str(f.get("path", "")).endswith(".ini")), None)
            data = str(ini.get("content") if ini else f"[env:{rec.board_id}]\n").encode("utf-8")
            media, filename = "text/plain", "platformio.ini"
        else:
            target = next((f for f in files if f.get("path") == file_path), None) if file_path else (files[0] if files else None)
            if not target:
                raise ValidationError("No firmware source file found to export.")
            base_name = str(target.get("path") or "main.cpp").replace("/", "_")
            data = str(target.get("content") or "").encode("utf-8")
            media, filename = "text/plain", base_name

        saved_out: Optional[ProjectFileOut] = None
        if save_to_project:
            if not rec.project_id:
                raise ValidationError("Bind this firmware project to a hardware project before saving to Vault.")
            proj = ProjectService.get_owned_project(db, rec.project_id, user)
            ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".txt"
            cat = classify_extension(filename)
            if cat is None:
                raise ValidationError(f"Extension '{ext}' is not supported by Project Vault storage.")
            fid = str(uuid.uuid4())
            stored = get_storage_backend().save(
                project_id=proj.id,
                category=cat.value,
                file_id=fid,
                extension=ext,
                data=data,
            )
            pf = ProjectFile(
                id=fid,
                project_id=proj.id,
                uploaded_by=user.id,
                original_filename=filename,
                storage_key=stored.storage_key,
                storage_backend=stored.backend,
                category=cat.value,
                content_type=media,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                metadata_json={"firmware_id": rec.id, "format": fmt},
            )
            db.add(pf)
            ProjectService._record_history(
                db=db,
                project_id=proj.id,
                actor_id=user.id,
                event_type="firmware_exported",
                module_name="firmware_embedded",
                summary=f"Saved firmware artifact '{filename}' to Project Vault.",
                payload={"firmware_id": rec.id, "format": fmt},
            )
            db.commit()
            db.refresh(pf)
            saved_out = ProjectFileOut.model_validate(pf)

        return data, media, filename, saved_out
