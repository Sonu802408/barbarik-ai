import json
import re
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.db.base import utc_now
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import get_ai_provider
from app.models.ai_brain import ProjectMemory
from app.models.user import User
from app.schemas.memory import (
    MEMORY_TYPES,
    MemoryExtractRequest,
    MemoryExtractResponse,
    ProjectMemoryCreate,
    ProjectMemoryListResponse,
    ProjectMemoryOut,
    ProjectMemoryUpdate,
)
from app.services.project_service import ProjectService


class MemoryService:
    """Manages long-term engineering memory strictly scoped by (user_id, project_id)."""

    @staticmethod
    def list_memories(
        db: Session,
        user: User,
        project_id: str,
        memory_type: Optional[str] = None,
        search: Optional[str] = None,
    ) -> ProjectMemoryListResponse:
        project = ProjectService.get_owned_project(db, project_id, user)
        stmt = select(ProjectMemory).where(
            ProjectMemory.user_id == user.id,
            ProjectMemory.project_id == project.id,
        )
        if memory_type:
            stmt = stmt.where(ProjectMemory.memory_type == memory_type)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                ProjectMemory.title.ilike(pattern) | ProjectMemory.content.ilike(pattern)
            )
        stmt = stmt.order_by(ProjectMemory.importance.desc(), ProjectMemory.updated_at.desc())
        rows = list(db.scalars(stmt).all())
        return ProjectMemoryListResponse(
            items=[ProjectMemoryOut.model_validate(r) for r in rows],
            total=len(rows),
        )

    @staticmethod
    def create_memory(
        db: Session,
        user: User,
        project_id: str,
        payload: ProjectMemoryCreate,
    ) -> ProjectMemoryOut:
        project = ProjectService.get_owned_project(db, project_id, user)
        cleaned_tags = [t.strip().lower() for t in payload.tags if t.strip()][:20]
        record = ProjectMemory(
            user_id=user.id,
            project_id=project.id,
            source_conversation_id=payload.source_conversation_id,
            source_message_id=payload.source_message_id,
            memory_type=payload.memory_type,
            title=payload.title.strip(),
            content=payload.content.strip(),
            importance=payload.importance,
            tags_json=cleaned_tags,
            metadata_json=payload.metadata_json,
        )
        db.add(record)
        ProjectService._record_history(
            db=db,
            project_id=project.id,
            actor_id=user.id,
            event_type="memory_saved",
            module_name="ai_brain",
            summary=f"Saved {payload.memory_type} memory: '{record.title}'.",
            payload={"memory_type": payload.memory_type},
        )
        db.commit()
        db.refresh(record)
        return ProjectMemoryOut.model_validate(record)

    @staticmethod
    def _get_owned_memory(
        db: Session,
        user: User,
        project_id: str,
        memory_id: str,
    ) -> ProjectMemory:
        ProjectService.get_owned_project(db, project_id, user)
        record = db.scalar(
            select(ProjectMemory).where(
                ProjectMemory.id == memory_id,
                ProjectMemory.project_id == project_id,
                ProjectMemory.user_id == user.id,
            )
        )
        if record is None:
            raise NotFoundError("ProjectMemory", memory_id)
        return record

    @staticmethod
    def update_memory(
        db: Session,
        user: User,
        project_id: str,
        memory_id: str,
        payload: ProjectMemoryUpdate,
    ) -> ProjectMemoryOut:
        record = MemoryService._get_owned_memory(db, user, project_id, memory_id)
        data = payload.model_dump(exclude_unset=True)
        if "tags" in data:
            record.tags_json = [t.strip().lower() for t in (data.pop("tags") or []) if t.strip()][:20]
        for field, val in data.items():
            setattr(record, field, val.strip() if isinstance(val, str) else val)
        record.updated_at = utc_now()
        db.commit()
        db.refresh(record)
        return ProjectMemoryOut.model_validate(record)

    @staticmethod
    def delete_memory(
        db: Session,
        user: User,
        project_id: str,
        memory_id: str,
    ) -> None:
        record = MemoryService._get_owned_memory(db, user, project_id, memory_id)
        db.delete(record)
        db.commit()

    @staticmethod
    def retrieve_relevant_memories(
        db: Session,
        user_id: str,
        project_id: str,
        query: str = "",
        limit: int = 12,
    ) -> List[ProjectMemory]:
        """Retrieve high-signal memories strictly isolated to (user_id, project_id)."""
        rows = list(
            db.scalars(
                select(ProjectMemory)
                .where(
                    ProjectMemory.user_id == user_id,
                    ProjectMemory.project_id == project_id,
                )
                .order_by(ProjectMemory.importance.desc(), ProjectMemory.updated_at.desc())
                .limit(60)
            ).all()
        )
        if not query.strip() or len(rows) <= limit:
            return rows[:limit]

        terms = {w for w in re.findall(r"[a-z0-9_]{3,}", query.lower())}

        def _score(mem: ProjectMemory) -> tuple[int, int]:
            haystack = f"{mem.title} {mem.content} {' '.join(mem.tags_json)}".lower()
            overlap = sum(1 for t in terms if t in haystack)
            return (overlap, mem.importance)

        ranked = sorted(rows, key=_score, reverse=True)
        return ranked[:limit]

    @staticmethod
    async def extract_and_save_insights(
        db: Session,
        user: User,
        project_id: str,
        payload: MemoryExtractRequest,
    ) -> MemoryExtractResponse:
        """Use the configured live AI provider to distill durable engineering memories from text."""
        ProjectService.get_owned_project(db, project_id, user)
        settings = get_settings()
        provider = get_ai_provider(settings)

        system_prompt = (
            "You are BARBARIK AI's Memory Curator. Extract ONLY durable, actionable engineering facts "
            "from the provided discussion text (requirements, selected components, design decisions, "
            "budget constraints, technical limitations, preferred technologies, unresolved problems, or "
            "progress milestones). Do NOT copy conversational filler.\n"
            f"Valid memory_type values: {', '.join(MEMORY_TYPES)}.\n"
            "Respond strictly with a JSON array of objects, each containing keys: "
            "memory_type, title, content, importance (1-5), tags (string array). Maximum 5 items."
        )

        result = await provider.generate(
            AIRequest(
                prompt=payload.text,
                system_prompt=system_prompt,
                temperature=0.1,
                max_tokens=1024,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            )
        )

        raw = result.content.strip()
        match = re.search(r"\[[\s\S]*\]", raw)
        items_data: list = []
        if match:
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, list):
                    items_data = parsed
            except ValueError:
                items_data = []

        extracted: List[ProjectMemoryCreate] = []
        for entry in items_data[:5]:
            if not isinstance(entry, dict):
                continue
            mtype = str(entry.get("memory_type", "discussion_insight"))
            if mtype not in MEMORY_TYPES:
                mtype = "discussion_insight"
            title = str(entry.get("title", "")).strip()[:200]
            content = str(entry.get("content", "")).strip()[:8000]
            if len(title) < 2 or len(content) < 2:
                continue
            importance = entry.get("importance", 3)
            if not isinstance(importance, int) or not (1 <= importance <= 5):
                importance = 3
            tags = [str(t) for t in (entry.get("tags") or []) if str(t).strip()][:10]
            extracted.append(
                ProjectMemoryCreate(
                    memory_type=mtype,  # type: ignore[arg-type]
                    title=title,
                    content=content,
                    importance=importance,
                    tags=tags,
                    source_conversation_id=payload.source_conversation_id,
                    source_message_id=payload.source_message_id,
                )
            )

        saved: List[ProjectMemoryOut] = []
        if payload.auto_save:
            for item in extracted:
                saved.append(MemoryService.create_memory(db, user, project_id, item))

        return MemoryExtractResponse(extracted=extracted, saved=saved)
