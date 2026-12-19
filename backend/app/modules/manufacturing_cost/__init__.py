from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class ManufacturingCostModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="manufacturing_cost",
            step_number=8,
            name="Manufacturing, BOM & Product Costing Studio",
            sidebar_label="Manufacturing Lab",
            description="Verified/estimated BOM, multi-currency cost calculator, geometry DFM checks, 11-material matrix, 3D print workflow & supplier quotes.",
            status="active",
            supported_file_categories=["document", "cad", "pcb", "pdf"],
            integration_contract="ManufacturingPlan + SupplierCatalogItem + Project.bom_summary_json",
            future_capabilities=[
                "10-bucket BOM & manufacturing cost rollout with INR/EUR/GBP/JPY/USD FX",
                "Real CAD geometry DFM checks & slicer workflow planning (Cura/PrusaSlicer)",
                "Exportable BOM CSV & 7-part Production Documentation package",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "bom_summary_json"
