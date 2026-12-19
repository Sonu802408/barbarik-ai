from app.modules.base import EngineeringModuleInterface, ModuleDescriptor


class SimulationTestingModule(EngineeringModuleInterface):
    def describe(self) -> ModuleDescriptor:
        return ModuleDescriptor(
            id="simulation_testing",
            step_number=6,
            name="Advanced Engineering Simulation Lab",
            sidebar_label="Simulation Lab",
            description="Electronics ODE/SPICE, Mechanical FEA/Modal, Thermal RC, Robotics URDF/SDF, Physics & Environmental Validation.",
            status="active",
            supported_file_categories=["document", "code", "image"],
            integration_contract="Project.simulation_summary_json + SimulationRun + ProjectHistory",
            future_capabilities=[
                "Built-in SciPy ODE Electronics, Beam FEA, Thermal RC, Planar Robotics & Physics Solvers",
                "External ngspice, Wokwi, FreeCAD FEM/CalculiX, Gazebo & ROS 2 Artifact Integration",
                "Compare runs, export URDF/SDF/SPICE/FEM decks & AI Simulation Assistant",
            ],
        )

    def get_project_slot_key(self) -> str:
        return "simulation_summary_json"
