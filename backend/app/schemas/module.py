from typing import Dict, List

from pydantic import BaseModel


class EngineeringModuleDescriptor(BaseModel):
    id: str
    step_number: int
    name: str
    sidebar_label: str
    description: str
    status: str
    supported_file_categories: List[str]
    integration_contract: str
    future_capabilities: List[str]


class ModuleRegistryResponse(BaseModel):
    modules: List[EngineeringModuleDescriptor]
    total: int
    step1_foundation_status: Dict[str, str]
