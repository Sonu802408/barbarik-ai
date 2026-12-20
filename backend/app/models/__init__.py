"""ORM models for BARBARIK AI."""

from app.models.agents import (
    AgentApprovalRequest,
    AgentAuditLog,
    AgentMessage,
    AgentTask,
    AgentWorkflowRun,
)
from app.models.ai_brain import ChatMessage, Conversation, ProjectMemory
from app.models.cad_design import CadDesign, CadDesignVersion
from app.models.companion import CompanionProfile, UserRelationship
from app.models.electronics import CircuitDesign, DatasheetDocument, ElectronicComponent
from app.models.file import ProjectFile
from app.models.firmware import FirmwareProject, FirmwareRelease
from app.models.gadget_engine import EngineeringKnowledgeEntry, GadgetConceptAnalysis
from app.models.manufacturing import ManufacturingPlan, SupplierCatalogItem
from app.models.project import Project, ProjectComponent, ProjectHistory
from app.models.simulation import SimulationRun
from app.models.user import User

__all__ = [
    "User",
    "Project",
    "ProjectComponent",
    "ProjectHistory",
    "ProjectFile",
    "Conversation",
    "ChatMessage",
    "ProjectMemory",
    "CompanionProfile",
    "UserRelationship",
    "GadgetConceptAnalysis",
    "EngineeringKnowledgeEntry",
    "CadDesign",
    "CadDesignVersion",
    "ElectronicComponent",
    "CircuitDesign",
    "DatasheetDocument",
    "SimulationRun",
    "FirmwareProject",
    "FirmwareRelease",
    "SupplierCatalogItem",
    "ManufacturingPlan",
    "AgentWorkflowRun",
    "AgentTask",
    "AgentMessage",
    "AgentApprovalRequest",
    "AgentAuditLog",
]
