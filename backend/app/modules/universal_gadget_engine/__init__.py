from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class UniversalGadgetEngineModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="universal_gadget_engine",
            step_number=3,
            name="Universal Gadget Engineering Engine",
            sidebar_label="Gadget Engine",
            description="Domain-agnostic system architect mapping any gadget or novel invention to engineering domains, feasibility, requirements, breakdown, and roadmap.",
            status="active",
            supported_file_categories=["image", "document", "code", "pdf"],
            integration_contract="Project.architecture_json + GadgetConceptAnalysis + EngineeringKnowledgeEntry",
            future_capabilities=[
                "Dynamic multi-domain gadget analysis & idea understanding",
                "Conditional 16-section architectural breakdown & feasibility",
                "Searchable curated engineering knowledge base & roadmap tracking",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "architecture_json"
