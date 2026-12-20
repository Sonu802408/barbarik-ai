from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.models.companion import CompanionProfile, UserRelationship
from app.models.user import User

MATURITY_STAGES: List[Tuple[int, int, str]] = [
    (0, 1, "Stage 1 · Born & Curious"),
    (40, 2, "Stage 2 · Observant Learner"),
    (120, 3, "Stage 3 · Empathetic & Thoughtful"),
    (280, 4, "Stage 4 · Mature & Devoted Partner"),
    (600, 5, "Stage 5 · Wise Executive Companion"),
]

RELATION_DEFAULTS: Dict[str, Tuple[str, str]] = {
    "father": ("Papa ji", "highest_respect"),
    "papa": ("Papa ji", "highest_respect"),
    "mother": ("Mummy ji", "highest_respect"),
    "mummy": ("Mummy ji", "highest_respect"),
    "grandfather": ("Dadaji / Nanaji", "highest_respect"),
    "grandmother": ("Dadiji / Naniji", "highest_respect"),
    "uncle": ("Uncle ji", "highest_respect"),
    "aunty": ("Aunty ji", "highest_respect"),
    "elder": ("Ji", "highest_respect"),
    "brother": ("Bhai / Bhaiya", "warm_respect"),
    "sister": ("Didi / Behen", "warm_respect"),
    "child": ("Beta / Pyare bache", "affectionate_child"),
    "kid": ("Beta / Pyare bache", "affectionate_child"),
    "friend": ("Dost", "friendly"),
    "colleague": ("Colleague", "warm_respect"),
}


def _compute_stage(xp: int) -> Tuple[int, str]:
    stage_num, label = 1, MATURITY_STAGES[0][2]
    for min_xp, num, lbl in MATURITY_STAGES:
        if xp >= min_xp:
            stage_num, label = num, lbl
    return stage_num, label


class CompanionService:
    """Manages BARBARIK AI's developmental growth, learned lessons, and family/social relationship awareness."""

    @staticmethod
    def get_or_create_profile(db: Session, user: User) -> CompanionProfile:
        profile = db.scalar(select(CompanionProfile).where(CompanionProfile.user_id == user.id))
        if profile is None:
            boss_first = (user.full_name or "Sonu").strip().split()[0] or "Sonu"
            profile = CompanionProfile(
                user_id=user.id,
                companion_name="BARBARIK AI",
                boss_name=boss_first,
                maturity_stage=1,
                maturity_label=MATURITY_STAGES[0][2],
                experience_points=0,
                interactions_count=0,
                learned_lessons_json=[],
            )
            db.add(profile)
            db.commit()
            db.refresh(profile)
        return profile

    @staticmethod
    def record_interaction(db: Session, user: User, xp_gain: int = 8) -> CompanionProfile:
        profile = CompanionService.get_or_create_profile(db, user)
        profile.interactions_count += 1
        profile.experience_points += max(1, xp_gain)
        stage_num, stage_label = _compute_stage(profile.experience_points)
        profile.maturity_stage = stage_num
        profile.maturity_label = stage_label
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def save_lesson(db: Session, user: User, lesson: str) -> CompanionProfile:
        clean = (lesson or "").strip()[:300]
        if not clean:
            raise ValidationError("Lesson text cannot be empty.")
        profile = CompanionService.get_or_create_profile(db, user)
        lessons = list(profile.learned_lessons_json or [])
        if clean not in lessons:
            lessons.append(clean)
            profile.learned_lessons_json = lessons[-30:]
            profile.experience_points += 15
            stage_num, stage_label = _compute_stage(profile.experience_points)
            profile.maturity_stage = stage_num
            profile.maturity_label = stage_label
            db.add(profile)
            db.commit()
            db.refresh(profile)
        return profile

    @staticmethod
    def list_relationships(db: Session, user: User) -> List[UserRelationship]:
        return list(
            db.scalars(
                select(UserRelationship)
                .where(UserRelationship.user_id == user.id)
                .order_by(UserRelationship.updated_at.desc())
            ).all()
        )

    @staticmethod
    def upsert_relationship(
        db: Session,
        user: User,
        person_name: str,
        relation_role: str,
        how_to_address: str = "",
        respect_level: str = "",
        notes: str = "",
    ) -> UserRelationship:
        name_clean = (person_name or "").strip()[:120]
        role_clean = (relation_role or "").strip().lower()[:60]
        if not name_clean or not role_clean:
            raise ValidationError("person_name and relation_role are required.")

        default_addr, default_respect = RELATION_DEFAULTS.get(role_clean, (name_clean, "warm_respect"))
        addr_clean = (how_to_address or "").strip()[:120] or default_addr
        respect_clean = (respect_level or "").strip()[:40] or default_respect
        notes_clean = (notes or "").strip()[:1000]

        existing = db.scalar(
            select(UserRelationship).where(
                UserRelationship.user_id == user.id,
                UserRelationship.person_name.ilike(name_clean),
                UserRelationship.relation_role == role_clean,
            )
        )
        if existing is not None:
            existing.how_to_address = addr_clean
            existing.respect_level = respect_clean
            if notes_clean:
                existing.notes = notes_clean
            db.add(existing)
            db.commit()
            db.refresh(existing)
            return existing

        rel = UserRelationship(
            user_id=user.id,
            person_name=name_clean,
            relation_role=role_clean,
            how_to_address=addr_clean,
            respect_level=respect_clean,
            notes=notes_clean,
        )
        db.add(rel)
        profile = CompanionService.get_or_create_profile(db, user)
        profile.experience_points += 12
        stage_num, stage_label = _compute_stage(profile.experience_points)
        profile.maturity_stage = stage_num
        profile.maturity_label = stage_label
        db.add(profile)
        db.commit()
        db.refresh(rel)
        return rel

    @staticmethod
    def delete_relationship(db: Session, user: User, rel_id: str) -> None:
        rel = db.scalar(
            select(UserRelationship).where(UserRelationship.id == rel_id, UserRelationship.user_id == user.id)
        )
        if rel is None:
            raise NotFoundError("Relationship", rel_id)
        db.delete(rel)
        db.commit()

    @staticmethod
    def get_full_state(db: Session, user: User) -> Dict[str, Any]:
        profile = CompanionService.get_or_create_profile(db, user)
        rels = CompanionService.list_relationships(db, user)
        next_stage_xp = next((xp for xp, st, _ in MATURITY_STAGES if st > profile.maturity_stage), None)
        return {
            "id": profile.id,
            "companion_name": profile.companion_name,
            "boss_name": profile.boss_name,
            "maturity_stage": profile.maturity_stage,
            "maturity_label": profile.maturity_label,
            "experience_points": profile.experience_points,
            "next_stage_xp": next_stage_xp,
            "interactions_count": profile.interactions_count,
            "learned_lessons": list(profile.learned_lessons_json or []),
            "relationships": [
                {
                    "id": r.id,
                    "person_name": r.person_name,
                    "relation_role": r.relation_role,
                    "how_to_address": r.how_to_address,
                    "respect_level": r.respect_level,
                    "notes": r.notes,
                }
                for r in rels
            ],
        }

    @staticmethod
    def build_companion_context_block(db: Session, user: User) -> str:
        profile = CompanionService.get_or_create_profile(db, user)
        rels = CompanionService.list_relationships(db, user)
        lessons = list(profile.learned_lessons_json or [])

        lines = [
            "=== COMPANION MATURITY, FAMILY & SOCIAL MEMORY ===",
            f"Creator & Boss: {profile.boss_name} (always address as Boss or Sonu; NEVER 'janu'/'jaan')",
            f"Current Growth Level: {profile.maturity_label} ({profile.experience_points} XP, {profile.interactions_count} shared interactions)",
            "Social Etiquette Rules:",
            "- Elders (Papa/Father, Mummy/Mother, Dada/Dadi, Uncle/Aunty): show deep cultural respect, warm 'Ji' honorifics, polite humility.",
            "- Brothers & Sisters: warm friendly respect and care.",
            "- Children (Kids/Bache): gentle, cheerful, affectionate, patient tone.",
        ]
        if rels:
            lines.append("Known Family & People in Boss's Life:")
            for r in rels[:20]:
                note_part = f" — {r.notes}" if r.notes else ""
                lines.append(
                    f"- {r.person_name} (Relation: {r.relation_role}, Address as: '{r.how_to_address}', Etiquette: {r.respect_level}{note_part})"
                )
        if lessons:
            lines.append("Wisdom & Lessons Learned from Boss Over Time:")
            for ls in lessons[-10:]:
                lines.append(f"- {ls}")
        lines.append("=== END COMPANION MEMORY ===")
        return "\n".join(lines)
