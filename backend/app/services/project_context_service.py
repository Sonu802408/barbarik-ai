import json
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ai_brain import Conversation
from app.models.user import User
from app.services.memory_service import MemoryService
from app.services.project_service import ProjectService
from app.services.workspace_service import WorkspaceService


class ProjectContextService:
    """Assembles strict, project-isolated engineering context for the AI Brain."""

    @staticmethod
    def save_social_relationship(
        user_id: str,
        person_name: str,
        relationship_role: str,
        notes: str = "",
    ) -> Dict[str, Any]:
        root = WorkspaceService.get_workspace_root(user_id, "social_memory")
        path = root / "relationships.json"
        data: Dict[str, Any] = {"maturity_interactions": 0, "relationships": []}
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data.update(loaded)
            except ValueError:
                pass

        rels: List[Dict[str, str]] = [
            r for r in (data.get("relationships") or []) if isinstance(r, dict)
        ]
        clean_name = person_name.strip()[:80]
        clean_role = relationship_role.strip()[:60]
        clean_notes = notes.strip()[:240]
        if clean_name and clean_role:
            rels = [r for r in rels if r.get("name", "").lower() != clean_name.lower()]
            rels.append({"name": clean_name, "role": clean_role, "notes": clean_notes})
            rels = rels[-40:]
        data["relationships"] = rels
        data["maturity_interactions"] = int(data.get("maturity_interactions") or 0) + 1
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"saved": True, "name": clean_name, "role": clean_role, "total_relationships": len(rels)}

    @staticmethod
    def get_social_profile_block(user_id: str) -> str:
        root = WorkspaceService.get_workspace_root(user_id, "social_memory")
        path = root / "relationships.json"
        if not path.is_file():
            return ""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return ""
        rels = data.get("relationships") or []
        if not rels:
            return ""
        lines = ["=== LEARNED FAMILY & SOCIAL RELATIONSHIPS (Remember & Respect Always) ==="]
        for r in rels[:25]:
            note_part = f" — {r.get('notes')}" if r.get("notes") else ""
            lines.append(f"- {r.get('name')} ({r.get('role')}){note_part}")
        lines.append("=== END SOCIAL RELATIONSHIPS ===")
        return "\n".join(lines)

    @staticmethod
    def build_project_context_block(
        db: Session,
        user: User,
        project_id: Optional[str],
        query: str = "",
        exclude_conversation_id: Optional[str] = None,
    ) -> str:
        social_block = ProjectContextService.get_social_profile_block(user.id)
        social_suffix = f"\n\n{social_block}" if social_block else ""

        if not project_id:
            return (
                "Active Project Context: None (General Companion & Universal Engineering Mode). "
                f"Do not assume details from any hidden project.{social_suffix}"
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
        if social_block:
            lines.append(social_block)
        return "\n".join(lines)
