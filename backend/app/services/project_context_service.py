from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ai_brain import Conversation
from app.models.user import User
from app.services.memory_service import MemoryService
from app.services.project_service import ProjectService


class ProjectContextService:
    """Assembles strict, project-isolated engineering context for the AI Brain."""

    @staticmethod
    def build_project_context_block(
        db: Session,
        user: User,
        project_id: Optional[str],
        query: str = "",
        exclude_conversation_id: Optional[str] = None,
    ) -> str:
        if not project_id:
            return (
                "Active Project Context: None (General Universal Gadget Engineering Mode). "
                "Do not assume details from any hidden project."
            )

        project = ProjectService.get_owned_project(db, project_id, user, with_relations=True)
        memories = MemoryService.retrieve_relevant_memories(
            db=db,
            user_id=user.id,
            project_id=project.id,
            query=query,
            limit=12,
        )

        # Previous discussions scoped strictly to THIS project
        prev_convs = list(
            db.scalars(
                select(Conversation)
                .where(
                    Conversation.user_id == user.id,
                    Conversation.project_id == project.id,
                )
                .order_by(Conversation.updated_at.desc())
                .limit(5)
            ).all()
        )
        prior_sessions = [
            f"- {c.title}" + (f": {c.summary[:180]}" if c.summary else "")
            for c in prev_convs
            if c.id != exclude_conversation_id
        ]

        lines = [
            "=== STRICT PROJECT-ISOLATED CONTEXT ===",
            f"Project ID: {project.id}",
            f"Project Name: {project.name}",
            f"Category: {project.category}",
            f"Current Status: {project.status}",
            f"Engineering Brief: {project.description or 'Not specified'}",
        ]

        if project.specifications_json:
            lines.append(f"Specifications: {project.specifications_json}")

        if project.components:
            comp_str = "; ".join(
                f"{c.name} (qty {c.quantity}, subsystem={c.subsystem}"
                + (f", pn={c.part_number}" if c.part_number else "")
                + ")"
                for c in project.components[:20]
            )
            lines.append(f"Selected Components: {comp_str}")

        if project.files:
            file_str = ", ".join(f"{f.original_filename} [{f.category}]" for f in project.files[:12])
            lines.append(f"Uploaded Artifacts: {file_str}")

        if memories:
            lines.append("Saved Long-Term Project Memories (use these decisions and constraints):")
            for mem in memories:
                lines.append(f"- [{mem.memory_type} | P{mem.importance}] {mem.title}: {mem.content}")

        if prior_sessions:
            lines.append("Previous Discussions in This Project:")
            lines.extend(prior_sessions)

        if project.history:
            recent_events = "; ".join(h.summary for h in project.history[:5])
            lines.append(f"Recent Project Activity: {recent_events}")

        lines.append("=== END PROJECT CONTEXT ===")
        return "\n".join(lines)
