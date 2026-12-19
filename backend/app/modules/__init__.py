"""Future engineering module packages and contracts (Steps 2-10)."""

from app.modules.ai_brain import AIBrainModule
from app.modules.ai_engineering_agents import AIEngineeringAgentsModule
from app.modules.base import EngineeringModuleInterface, ModuleDescriptor
from app.modules.cad_engineering import CADEngineeringModule
from app.modules.documentation_reporting import DocumentationReportingModule
from app.modules.electronics_circuit import ElectronicsCircuitModule
from app.modules.firmware_embedded import FirmwareEmbeddedModule
from app.modules.manufacturing_cost import ManufacturingCostModule
from app.modules.pcb_engineering import PCBEngineeringModule
from app.modules.simulation_testing import SimulationTestingModule
from app.modules.universal_gadget_engine import UniversalGadgetEngineModule

ALL_MODULE_INSTANCES: list[EngineeringModuleInterface] = [
    AIBrainModule(),
    UniversalGadgetEngineModule(),
    CADEngineeringModule(),
    ElectronicsCircuitModule(),
    PCBEngineeringModule(),
    SimulationTestingModule(),
    FirmwareEmbeddedModule(),
    ManufacturingCostModule(),
    AIEngineeringAgentsModule(),
    DocumentationReportingModule(),
]

__all__ = [
    "EngineeringModuleInterface",
    "ModuleDescriptor",
    "ALL_MODULE_INSTANCES",
]
