from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class DocumentationReportingModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="documentation_reporting",
            step_number=10,
            name="Documentation & Reporting",
            sidebar_label="Documentation",
            description="Unified project engineering dossiers, 12-stage workflow checkpoints, BOM/cost exports, and system backup/audit reporting.",
            status="active",
            supported_file_categories=["pdf", "document", "image"],
            integration_contract="Project.documentation_json + ProjectFile(pdf|document)",
            future_capabilities=[
                "Technical specification & PRD generation",
                "Manufacturing & assembly packet export",
                "Revision history & sign-off reports",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "documentation_json"
