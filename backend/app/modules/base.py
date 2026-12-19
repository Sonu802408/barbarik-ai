from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass(frozen=True)
class ModuleDescriptor:
    id: str
    step_number: int
    name: str
    sidebar_label: str
    description: str
    status: str
    supported_file_categories: List[str]
    integration_contract: str
    future_capabilities: List[str] = field(default_factory=list)


class EngineeringModuleInterface(ABC):
    """Contract that every future BARBARIK AI engineering module (Steps 2-10) implements."""

    @abstractmethod
    def describe(self) -> ModuleDescriptor:
        """Return metadata, lifecycle status, and supported artifact categories."""

    @abstractmethod
    def get_project_slot_key(self) -> str:
        """Return the Project JSON field or subsystem key owned by this module."""

    def validate_integration_inputs(self, project_payload: Dict[str, Any]) -> Dict[str, Any]:
        """Validate whether a project has the baseline fields required for this module."""
        return {
            "module_id": self.describe().id,
            "ready_for_future_execution": bool(project_payload.get("name")),
            "slot_key": self.get_project_slot_key(),
        }
