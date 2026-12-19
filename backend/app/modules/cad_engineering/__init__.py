from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class CADEngineeringModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="cad_engineering",
            step_number=4,
            name="3D Design & CAD Studio",
            sidebar_label="3D Design Studio",
            description="Parametric 3D CAD workspace, reusable mechanical components, assembly hierarchy & joints, design analysis, and STL/OBJ/GLB/3MF/SCAD/FreeCAD export.",
            status="active",
            supported_file_categories=["cad", "model_3d", "image"],
            integration_contract="Project.cad_metadata_json + CadDesign + ProjectFile(cad|model_3d)",
            future_capabilities=[
                "Parametric shell, mechanical parts & assembly joint kinematics",
                "Interactive Three.js / R3F studio with Perspective/Ortho & measurement",
                "STL, OBJ, GLB, 3MF, OpenSCAD, FreeCAD & STEP (via FreeCAD/OCCT) export",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "cad_metadata_json"
