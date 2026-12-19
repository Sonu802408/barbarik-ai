from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class ElectronicsCircuitModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="electronics_circuit",
            step_number=5,
            name="Electronics & Circuit Design",
            sidebar_label="Electronics Studio",
            description="Interactive schematic workspace, 20-category component library, AI circuit & wiring synthesis, electrical calculators, power safety & PDF datasheet extraction.",
            status="active",
            supported_file_categories=["pcb", "pdf", "document"],
            integration_contract="Project.electronics_json + ElectronicComponent + CircuitDesign + DatasheetDocument",
            future_capabilities=[
                "Interactive schematic wiring & deterministic pin/ERC validation",
                "10 electrical engineering calculators & battery/power safety analyzer",
                "Page-indexed PDF datasheet specification extractor",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "electronics_json"
