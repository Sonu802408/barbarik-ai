from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: Dict[str, Any] = {}


class MessageResponse(BaseModel):
    message: str


class HealthResponse(BaseModel):
    status: str
    app_name: str
    tagline: str
    version: str
    environment: str
    database_connected: bool
    database_dialect: str
    database_message: str
    storage_backend: str
    ai_provider: str
    ai_configured: bool
    timestamp: datetime
    details: Optional[Dict[str, Any]] = None
