from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class FirmwareEmbeddedModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="firmware_embedded",
            step_number=7,
            name="Firmware & Embedded Development Lab",
            sidebar_label="Firmware Lab",
            description="Embedded workspace, MCU toolchains, g++/Python syntax checks, 10-protocol comms, Companion Apps, TinyML, OTA & AI Debug.",
            status="active",
            supported_file_categories=["code", "document"],
            integration_contract="FirmwareProject + FirmwareRelease + ProjectFile(code)",
            future_capabilities=[
                "Target MCU boards: Arduino, ESP32, ESP8266, STM32, Raspberry Pi Pico / RP2040",
                "Real MinGW g++ / Python AST compiler checks & unsafe pin inspection",
                "HMAC-SHA256 OTA manifests, TinyML memory budgeting & companion scaffolds",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "architecture_json"
