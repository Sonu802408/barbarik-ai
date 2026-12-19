from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models.ai_brain import ChatMessage, Conversation
from app.schemas.chat import ChatMessageOut


class MessageService:
    """Persists and queries chat messages within conversations."""

    @staticmethod
    def add_message(
        db: Session,
        conversation: Conversation,
        role: str,
        content: str,
        action_type: str = "chat",
        provider: Optional[str] = None,
        model: Optional[str] = None,
        status: str = "completed",
        usage_json: Optional[Dict[str, Any]] = None,
        analysis_json: Optional[Dict[str, Any]] = None,
    ) -> ChatMessage:
        msg = ChatMessage(
            conversation_id=conversation.id,
            role=role,
            content=content,
            action_type=action_type,
            provider=provider,
            model=model,
            status=status,
            usage_json=usage_json or {},
            analysis_json=analysis_json or {},
        )
        db.add(msg)
        conversation.updated_at = utc_now()
        if role == "user" and conversation.title == "New Engineering Session" and content.strip():
            first_line = content.strip().splitlines()[0][:72]
            conversation.title = first_line
        if role == "assistant" and content.strip():
            conversation.summary = content.strip()[:280]
        db.flush()
        return msg

    @staticmethod
    def get_recent_turns(
        db: Session,
        conversation_id: str,
        limit: int = 16,
    ) -> List[Dict[str, str]]:
        rows = list(
            db.scalars(
                select(ChatMessage)
                .where(ChatMessage.conversation_id == conversation_id)
                .order_by(ChatMessage.created_at.desc())
                .limit(limit)
            ).all()
        )
        rows.reverse()
        return [
            {"role": m.role, "content": m.content}
            for m in rows
            if m.role in ("user", "assistant") and m.content.strip()
        ]

    @staticmethod
    def get_latest_user_and_assistant(
        db: Session,
        conversation_id: str,
    ) -> tuple[Optional[ChatMessage], Optional[ChatMessage]]:
        rows = list(
            db.scalars(
                select(ChatMessage)
                .where(ChatMessage.conversation_id == conversation_id)
                .order_by(ChatMessage.created_at.asc())
            ).all()
        )
        last_user = None
        last_assistant = None
        for row in rows:
            if row.role == "user":
                last_user = row
                last_assistant = None
            elif row.role == "assistant":
                last_assistant = row
        return last_user, last_assistant

    @staticmethod
    def to_out(msg: ChatMessage) -> ChatMessageOut:
        return ChatMessageOut.model_validate(msg)
