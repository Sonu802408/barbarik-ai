from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class AIEngineeringAgentsModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="ai_engineering_agents",
            step_number=9,
            name="Multi-Agent AI Engineering System",
            sidebar_label="Agent Orchestrator",
            description="10-agent orchestrator coordinating Chief, Mechanical, Electronics, PCB, 3D CAD, Simulation, Firmware, AI/Software, Manufacturing & Safety agents.",
            status="active",
            supported_file_categories=["document", "code"],
            integration_contract="app.integrations.ai.base.AIProvider + ProjectHistory",
            future_capabilities=[
                "Multi-agent design review & conflict resolution",
                "Compliance & safety pre-check (FCC/CE/UL)",
                "Autonomous design iteration pipelines",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "architecture_json"
