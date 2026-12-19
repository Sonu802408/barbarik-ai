from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.base import utc_now
from app.models.ai_brain import ChatMessage, Conversation
from app.models.user import User
from app.schemas.chat import (
    ChatMessageOut,
    ConversationCreate,
    ConversationDetailOut,
    ConversationListResponse,
    ConversationSummaryOut,
    ConversationUpdate,
)
from app.services.project_service import ProjectService


class ConversationService:
    """Manages persistent AI engineering conversations scoped by user and optional project."""

    @staticmethod
    def get_owned_conversation(
        db: Session,
        conversation_id: str,
        user: User,
        with_messages: bool = False,
    ) -> Conversation:
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        if with_messages:
            stmt = stmt.options(selectinload(Conversation.messages))
        conv = db.scalar(stmt)
        if conv is None:
            raise NotFoundError("Conversation", conversation_id)
        if conv.user_id != user.id:
            raise ForbiddenError("You do not have access to this conversation.")
        return conv

    @staticmethod
    def _to_summary(conv: Conversation, msg_count: int) -> ConversationSummaryOut:
        return ConversationSummaryOut(
            id=conv.id,
            user_id=conv.user_id,
            project_id=conv.project_id,
            title=conv.title,
            expertise_level=conv.expertise_level,
            summary=conv.summary,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=msg_count,
        )

    @staticmethod
    def list_conversations(
        db: Session,
        user: User,
        project_id: Optional[str] = None,
        search: Optional[str] = None,
    ) -> ConversationListResponse:
        stmt = select(Conversation).where(Conversation.user_id == user.id)
        if project_id:
            ProjectService.get_owned_project(db, project_id, user)
            stmt = stmt.where(Conversation.project_id == project_id)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                Conversation.title.ilike(pattern) | Conversation.summary.ilike(pattern)
            )
        stmt = stmt.order_by(Conversation.updated_at.desc())
        convs = list(db.scalars(stmt).all())

        counts: dict[str, int] = {}
        if convs:
            ids = [c.id for c in convs]
            rows = db.execute(
                select(ChatMessage.conversation_id, func.count(ChatMessage.id))
                .where(ChatMessage.conversation_id.in_(ids))
                .group_by(ChatMessage.conversation_id)
            ).all()
            counts = {cid: cnt for cid, cnt in rows}

        items = [ConversationService._to_summary(c, counts.get(c.id, 0)) for c in convs]
        return ConversationListResponse(items=items, total=len(items))

    @staticmethod
    def create_conversation(
        db: Session,
        user: User,
        payload: ConversationCreate,
    ) -> ConversationDetailOut:
        if payload.project_id:
            ProjectService.get_owned_project(db, payload.project_id, user)

        conv = Conversation(
            user_id=user.id,
            project_id=payload.project_id,
            title=payload.title.strip(),
            expertise_level=payload.expertise_level,
            summary="",
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return ConversationDetailOut(
            id=conv.id,
            user_id=conv.user_id,
            project_id=conv.project_id,
            title=conv.title,
            expertise_level=conv.expertise_level,
            summary=conv.summary,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=0,
            messages=[],
        )

    @staticmethod
    def get_conversation_detail(
        db: Session,
        conversation_id: str,
        user: User,
    ) -> ConversationDetailOut:
        conv = ConversationService.get_owned_conversation(
            db, conversation_id, user, with_messages=True
        )
        msgs = [ChatMessageOut.model_validate(m) for m in conv.messages]
        return ConversationDetailOut(
            id=conv.id,
            user_id=conv.user_id,
            project_id=conv.project_id,
            title=conv.title,
            expertise_level=conv.expertise_level,
            summary=conv.summary,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=len(msgs),
            messages=msgs,
        )

    @staticmethod
    def update_conversation(
        db: Session,
        conversation_id: str,
        user: User,
        payload: ConversationUpdate,
    ) -> ConversationSummaryOut:
        conv = ConversationService.get_owned_conversation(
            db, conversation_id, user, with_messages=True
        )
        data = payload.model_dump(exclude_unset=True)
        if "project_id" in data and data["project_id"] is not None:
            ProjectService.get_owned_project(db, data["project_id"], user)
        for field, val in data.items():
            setattr(conv, field, val.strip() if isinstance(val, str) else val)
        conv.updated_at = utc_now()
        db.commit()
        db.refresh(conv)
        return ConversationService._to_summary(conv, len(conv.messages))

    @staticmethod
    def delete_conversation(db: Session, conversation_id: str, user: User) -> None:
        conv = ConversationService.get_owned_conversation(db, conversation_id, user)
        db.delete(conv)
        db.commit()

    @staticmethod
    def clear_messages(db: Session, conversation_id: str, user: User) -> ConversationDetailOut:
        conv = ConversationService.get_owned_conversation(
            db, conversation_id, user, with_messages=True
        )
        for msg in list(conv.messages):
            db.delete(msg)
        conv.summary = ""
        conv.updated_at = utc_now()
        db.commit()
        return ConversationService.get_conversation_detail(db, conversation_id, user)
