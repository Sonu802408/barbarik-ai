from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class PCBEngineeringModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="pcb_engineering",
            step_number=5,
            name="PCB Design & KiCad Studio",
            sidebar_label="PCB Design",
            description="Schematic-to-PCB layout sync, multilayer stackup & ground planes, deterministic DRC rules, BOM CSV, and genuine KiCad (.kicad_sch/.kicad_pcb) export.",
            status="active",
            supported_file_categories=["pcb", "cad", "image"],
            integration_contract="Project.electronics_json + CircuitDesign.pcb_json + ProjectFile(pcb)",
            future_capabilities=[
                "KiCad S-expression schematic & PCB package generation",
                "Clearance, track width, via, footprint & manufacturing checks",
                "Gerber & drill export via host kicad-cli when installed",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "electronics_json"
