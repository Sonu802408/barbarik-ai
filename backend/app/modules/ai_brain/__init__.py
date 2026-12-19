from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class AIBrainModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="ai_brain",
            step_number=2,
            name="AI Brain",
            sidebar_label="AI Engineering Chat",
            description="Multi-provider engineering reasoning core with persistent project memory, streaming conversations, and 12-stage concept analysis.",
            status="active",
            supported_file_categories=["document", "pdf", "code"],
            integration_contract="app.services.chat_service.ChatService + app.services.memory_service.MemoryService + Project.specifications_json",
            future_capabilities=[
                "Multi-turn project-aware engineering chat with SSE streaming",
                "12-stage structured reasoning pipeline for any gadget concept",
                "Long-term isolated per-project memory & insight extraction",
                "10 engineering chat actions across beginner, intermediate, and advanced depth",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "specifications_json"
