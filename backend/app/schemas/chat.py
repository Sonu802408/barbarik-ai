from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

ExpertiseLevel = Literal["beginner", "intermediate", "advanced"]

CHAT_ACTION_TYPES = (
    "chat",
    "explain",
    "simplify",
    "project_plan",
    "technical_risks",
    "suggest_components",
    "compare_alternatives",
    "review_design",
    "missing_requirements",
    "summarize_project",
    "structured_analysis",
)

ChatActionType = Literal[
    "chat",
    "explain",
    "simplify",
    "project_plan",
    "technical_risks",
    "suggest_components",
    "compare_alternatives",
    "review_design",
    "missing_requirements",
    "summarize_project",
    "structured_analysis",
]


class ConversationCreate(BaseModel):
    title: str = Field(default="New Engineering Session", min_length=1, max_length=200)
    project_id: Optional[str] = None
    expertise_level: ExpertiseLevel = "intermediate"


class ConversationUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    project_id: Optional[str] = None
    expertise_level: Optional[ExpertiseLevel] = None


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    action_type: str
    provider: Optional[str] = None
    model: Optional[str] = None
    status: str
    usage_json: Dict[str, Any] = {}
    analysis_json: Dict[str, Any] = {}
    created_at: datetime


class ConversationSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: Optional[str] = None
    title: str
    expertise_level: str
    summary: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ConversationDetailOut(ConversationSummaryOut):
    messages: List[ChatMessageOut] = []


class ConversationListResponse(BaseModel):
    items: List[ConversationSummaryOut]
    total: int


class ChatAttachmentIn(BaseModel):
    filename: str = Field(min_length=1, max_length=240)
    mime_type: str = Field(min_length=1, max_length=120)
    base64_data: str = Field(min_length=1, max_length=12_000_000)


class ChatSendRequest(BaseModel):
    content: str = Field(min_length=1, max_length=16000)
    action_type: ChatActionType = "chat"
    target_text: Optional[str] = Field(default=None, max_length=8000)
    agent_mode: bool = False
    attachments: List[ChatAttachmentIn] = Field(default_factory=list, max_length=30)
    temperature: float = Field(default=0.3, ge=0.0, le=1.5)
    max_tokens: int = Field(default=2048, ge=128, le=8192)


class ChatSendResponse(BaseModel):
    conversation: ConversationSummaryOut
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut


class EngineeringAnalysisRequest(BaseModel):
    idea_prompt: str = Field(min_length=3, max_length=16000)
    temperature: float = Field(default=0.25, ge=0.0, le=1.0)
    max_tokens: int = Field(default=3072, ge=256, le=8192)
