from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


FirmwareFramework = Literal[
    "arduino",
    "esp_idf",
    "micropython",
    "stm32cube_hal",
    "pico_sdk",
    "zephyr_rtos",
    "bare_metal_c",
]


class FirmwareFileItem(BaseModel):
    path: str = Field(..., min_length=1, max_length=200)
    language: str = Field(default="cpp", max_length=32)
    content: str = Field(default="")


class FirmwareProjectCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    board_id: str = Field(default="esp32_devkit", max_length=80)
    framework: FirmwareFramework = "arduino"
    version: str = Field(default="0.1.0", max_length=40)
    project_id: Optional[str] = None
    circuit_design_id: Optional[str] = None


class FirmwareProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    board_id: Optional[str] = None
    framework: Optional[FirmwareFramework] = None
    version: Optional[str] = None
    port_name: Optional[str] = None
    files_json: Optional[List[Dict[str, Any]]] = None
    settings_json: Optional[Dict[str, Any]] = None
    comm_config_json: Optional[Dict[str, Any]] = None


class FirmwareProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: Optional[str] = None
    circuit_design_id: Optional[str] = None
    name: str
    description: str
    board_id: str
    framework: str
    version: str
    port_name: str
    files_json: List[Dict[str, Any]]
    settings_json: Dict[str, Any]
    build_logs_json: Dict[str, Any]
    comm_config_json: Dict[str, Any]
    companion_app_json: Dict[str, Any]
    tinyml_config_json: Dict[str, Any]
    ota_manifest_json: Dict[str, Any]
    created_at: datetime
    updated_at: datetime


class FirmwareListResponse(BaseModel):
    items: List[FirmwareProjectOut]
    total: int


class FirmwareBuildRequest(BaseModel):
    strict_target_build: bool = Field(
        default=False,
        description="If true, require external MCU compiler (arduino-cli/pio/arm-none-eabi-gcc) instead of host g++ syntax check.",
    )


class FirmwareFlashRequest(BaseModel):
    port_name: Optional[str] = None
    baud_rate: int = Field(default=115200, ge=1200, le=3000000)


class FirmwareCommTestRequest(BaseModel):
    protocol: Literal["usb_serial", "uart", "i2c", "spi", "ble", "wifi", "mqtt", "http", "websocket", "can"]
    target: str = Field(default="", max_length=300)
    payload: str = Field(default="PING", max_length=2000)
    settings: Dict[str, Any] = Field(default_factory=dict)


class CompanionAppGenerateRequest(BaseModel):
    app_platform: Literal["web_serial_ble", "react_native_expo", "python_desktop"] = "web_serial_ble"
    device_name: str = Field(default="BarbarikGadget", max_length=100)
    features: List[str] = Field(
        default_factory=lambda: [
            "pairing",
            "dashboard",
            "sensor_monitoring",
            "configuration",
            "remote_commands",
            "notifications",
            "ota_updates",
            "data_visualization",
        ]
    )


class TinyMLConfigureRequest(BaseModel):
    task_type: Literal[
        "sensor_classification",
        "basic_object_detection",
        "voice_commands",
        "gesture_recognition",
        "anomaly_detection",
    ]
    quantization: Literal["int8", "float16", "float32"] = "int8"
    input_features: int = Field(default=6, ge=1, le=65536)
    num_classes: int = Field(default=4, ge=1, le=1000)
    sample_rate_hz: int = Field(default=100, ge=1, le=100000)
    model_params_k: float = Field(default=24.0, ge=0.5, le=20000.0)


class FirmwareReleaseCreate(BaseModel):
    version: str = Field(..., min_length=3, max_length=40)
    changelog: str = Field(default="", max_length=2000)
    signing_secret: str = Field(default="barbarik-dev-ota-key", min_length=4, max_length=200)


class FirmwareReleaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    firmware_project_id: str
    user_id: str
    version: str
    changelog: str
    build_status: str
    target_binary_produced: bool
    artifact_sha256: str
    hmac_signature: str
    estimated_flash_bytes: int
    estimated_ram_bytes: int
    manifest_json: Dict[str, Any]
    created_at: datetime


class FirmwareOtaVerifyRequest(BaseModel):
    release_id: str
    signing_secret: str = Field(..., min_length=4, max_length=200)


class FirmwareDeviceConfigRequest(BaseModel):
    device_id: Optional[str] = Field(default=None, max_length=120)
    hardware_uid: Optional[str] = Field(default=None, max_length=120)
    current_slot: Optional[Literal["ota_0", "ota_1", "factory"]] = None
    device_status: Optional[Literal["unprovisioned", "staged", "online", "rollback_pending", "offline"]] = None
    rollout_channel: Optional[Literal["dev", "beta", "stable"]] = None
    device_config: Optional[Dict[str, Any]] = None
    log_message: Optional[str] = Field(default=None, max_length=500)


class FirmwareLocalDiagnosticsRequest(BaseModel):
    serial_logs: str = Field(default="", max_length=8000)
    compiler_errors: str = Field(default="", max_length=8000)


class FirmwareAiGenerateRequest(BaseModel):
    firmware_project_id: Optional[str] = None
    project_id: Optional[str] = None
    board_id: str = Field(default="esp32_devkit")
    framework: FirmwareFramework = "arduino"
    target_kind: Literal[
        "firmware",
        "sensor_driver",
        "motor_control",
        "display_code",
        "ble_app",
        "wifi_app",
        "iot_communication",
        "power_management",
        "device_configuration",
        "calibration_routine",
    ] = "firmware"
    requirements: str = Field(..., min_length=5, max_length=4000)


class FirmwareAiDebugRequest(BaseModel):
    firmware_project_id: Optional[str] = None
    question: str = Field(
        default="Review firmware architecture, compiler errors, unsafe pin usage, memory and power efficiency.",
        max_length=2000,
    )
    serial_logs: str = Field(default="", max_length=8000)
    compiler_errors: str = Field(default="", max_length=8000)


class FirmwareExportRequest(BaseModel):
    file_path: Optional[str] = None
    format: Literal["source_file", "companion_bundle", "ota_manifest", "platformio_ini"] = "source_file"
    save_to_project: bool = False
