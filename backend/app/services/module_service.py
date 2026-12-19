from dataclasses import asdict

from app.modules import ALL_MODULE_INSTANCES
from app.schemas.module import EngineeringModuleDescriptor, ModuleRegistryResponse


class ModuleService:
    @staticmethod
    def get_registry() -> ModuleRegistryResponse:
        descriptors = [
            EngineeringModuleDescriptor(**asdict(module.describe()))
            for module in ALL_MODULE_INSTANCES
        ]
        return ModuleRegistryResponse(
            modules=descriptors,
            total=len(descriptors),
            step1_foundation_status={
                "authentication": "active",
                "project_management": "active",
                "file_storage": "active",
                "ai_provider_abstraction": "active",
                "ai_brain_chat_and_memory": "active",
                "universal_gadget_engine": "active",
                "cad_engineering": "active",
                "electronics_circuit": "active",
                "pcb_engineering": "active",
                "simulation_testing": "active",
                "firmware_embedded": "active",
                "manufacturing_cost": "active",
                "ai_engineering_agents": "active",
                "documentation_reporting": "active",
                "all_10_modules_integrated": "active",
            },
        )
