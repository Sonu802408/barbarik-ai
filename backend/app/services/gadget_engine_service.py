import base64
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, ServiceUnavailableError, ValidationError
from app.db.base import utc_now
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import get_ai_provider
from app.integrations.storage.local import get_storage_backend
from app.models.ai_brain import Conversation
from app.models.file import ProjectFile
from app.models.gadget_engine import GadgetConceptAnalysis
from app.models.user import User
from app.schemas.chat import ChatSendRequest, ChatSendResponse, ConversationCreate
from app.schemas.gadget_engine import (
    ALLOWED_IMAGE_MIMES,
    BREAKDOWN_SECTIONS,
    CompareAlternativesRequest,
    CreateProjectFromAnalysisRequest,
    ENGINEERING_DOMAINS,
    FollowUpChatRequest,
    GadgetAnalysisListResponse,
    GadgetAnalysisOut,
    GadgetAnalyzeRequest,
    RequirementsUpdateRequest,
    RoadmapUpdateRequest,
)
from app.schemas.memory import ProjectMemoryCreate
from app.schemas.project import ProjectComponentCreate, ProjectCreate, ProjectDetailOut
from app.services.chat_service import ChatService
from app.services.conversation_service import ConversationService
from app.services.knowledge_service import EngineeringKnowledgeService
from app.services.memory_service import MemoryService
from app.services.message_service import MessageService
from app.services.project_context_service import ProjectContextService
from app.services.project_service import ProjectService


def _extract_json_dict(raw_content: str) -> Dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw_content)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        brace_match = re.search(r"\{[\s\S]*\}", raw_content)
        candidate = brace_match.group(0) if brace_match else None
    if not candidate:
        return {}
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


def _format_breakdown_markdown(
    title: str,
    domains: List[Dict[str, Any]],
    feasibility: Dict[str, Any],
    breakdown: Dict[str, Any],
    questions: List[str],
) -> str:
    domain_list = ", ".join(d.get("domain", "") for d in domains if d.get("domain")) or "Multi-domain"
    lines = [
        f"## {title} — Universal Gadget Engineering Analysis",
        f"**Detected Engineering Domains:** {domain_list}",
        f"**Preliminary Feasibility:** {feasibility.get('technical_feasibility', 'Pending review')} "
        f"(Complexity: {feasibility.get('estimated_complexity', 'Unspecified')})",
        "> *Note: This is a preliminary AI engineering estimate. No physical testing, simulation, or regulatory certification has been performed yet.*",
    ]
    for key in BREAKDOWN_SECTIONS:
        val = breakdown.get(key)
        if not val:
            continue
        heading = key.replace("_", " ").title()
        lines.append(f"### {heading}")
        if isinstance(val, list):
            lines.extend(f"- {item}" for item in val)
        elif isinstance(val, dict):
            lines.extend(f"- **{k}**: {v}" for k, v in val.items())
        else:
            lines.append(str(val))
    if questions:
        lines.append("### Missing Information & Follow-Up Questions")
        lines.extend(f"- {q}" for q in questions)
    return "\n\n".join(lines)


class GadgetEngineService:
    """Step 3 Universal Gadget Engineering Engine integrating AI Brain, Knowledge Base & Projects."""

    @staticmethod
    def get_owned_analysis(
        db: Session,
        analysis_id: str,
        user: User,
    ) -> GadgetConceptAnalysis:
        record = db.scalar(
            select(GadgetConceptAnalysis).where(GadgetConceptAnalysis.id == analysis_id)
        )
        if record is None:
            raise NotFoundError("GadgetConceptAnalysis", analysis_id)
        if record.user_id != user.id:
            raise ForbiddenError("You do not have access to this gadget engineering analysis.")
        return record

    @staticmethod
    def list_analyses(
        db: Session,
        user: User,
        project_id: Optional[str] = None,
    ) -> GadgetAnalysisListResponse:
        stmt = select(GadgetConceptAnalysis).where(GadgetConceptAnalysis.user_id == user.id)
        if project_id:
            ProjectService.get_owned_project(db, project_id, user)
            stmt = stmt.where(GadgetConceptAnalysis.project_id == project_id)
        stmt = stmt.order_by(GadgetConceptAnalysis.updated_at.desc())
        rows = list(db.scalars(stmt).all())
        return GadgetAnalysisListResponse(
            items=[GadgetAnalysisOut.model_validate(r) for r in rows],
            total=len(rows),
        )

    @staticmethod
    def _collect_attachments(
        db: Session,
        user: User,
        payload: GadgetAnalyzeRequest,
    ) -> Tuple[List[Dict[str, str]], List[Dict[str, Any]], List[str]]:
        """Collect multimodal image inputs and text artifact references from uploads & project files."""
        ai_attachments: List[Dict[str, str]] = []
        stored_meta: List[Dict[str, Any]] = []
        text_notes: List[str] = []

        for att in payload.attachments:
            ai_attachments.append(
                {
                    "filename": att.filename,
                    "mime_type": att.mime_type,
                    "base64_data": att.base64_data,
                }
            )
            stored_meta.append(
                {"filename": att.filename, "mime_type": att.mime_type, "source": "inline_upload"}
            )

        if payload.project_file_ids:
            if not payload.project_id:
                raise ValidationError("project_id is required when referencing project_file_ids.")
            ProjectService.get_owned_project(db, payload.project_id, user)
            files = list(
                db.scalars(
                    select(ProjectFile).where(
                        ProjectFile.project_id == payload.project_id,
                        ProjectFile.id.in_(payload.project_file_ids),
                    )
                ).all()
            )
            storage = get_storage_backend()
            for f in files:
                stored_meta.append(
                    {
                        "file_id": f.id,
                        "filename": f.original_filename,
                        "category": f.category,
                        "mime_type": f.content_type,
                        "source": "project_vault",
                    }
                )
                if f.content_type in ALLOWED_IMAGE_MIMES and f.size_bytes <= 4_500_000:
                    try:
                        raw_bytes = storage.read(f.storage_key)
                        ai_attachments.append(
                            {
                                "filename": f.original_filename,
                                "mime_type": f.content_type,
                                "base64_data": base64.b64encode(raw_bytes).decode("ascii"),
                            }
                        )
                    except FileNotFoundError:
                        text_notes.append(f"Referenced file missing from storage: {f.original_filename}")
                elif f.category in ("document", "code") and f.size_bytes <= 64_000:
                    try:
                        excerpt = storage.read(f.storage_key).decode("utf-8", errors="ignore")[:3000]
                        text_notes.append(f"Attached document ({f.original_filename}):\n{excerpt}")
                    except FileNotFoundError:
                        pass
                else:
                    text_notes.append(f"Attached project artifact: {f.original_filename} [{f.category}]")

        return ai_attachments, stored_meta, text_notes

    @staticmethod
    def _build_engine_prompts(
        idea_prompt: str,
        reference_product: str,
        requirements_overrides: Dict[str, Any],
        project_context: str,
        knowledge_entries: list,
        extra_artifact_notes: List[str],
    ) -> Tuple[str, str]:
        kb_lines = [
            f"- [{e.entry_type} | {e.domain}] {e.name}: {e.summary} (Source: {e.source_reference})"
            for e in knowledge_entries
        ]
        system_prompt = (
            "You are BARBARIK AI's Universal Gadget Engineering Engine (Step 3).\n"
            "You architect ANY hardware, electromechanical, IoT, robotics, wearable, aerial, audio, "
            "or completely novel experimental invention dynamically—never restrict yourself to a fixed catalog.\n\n"
            "CRITICAL ENGINEERING RULES:\n"
            "1. NEVER invent user requirements that were not stated. If power, budget, size/weight, environment, "
            "connectivity, safety, lifetime, or manufacturing constraints are not specified, mark them as "
            "'Not specified by user' and add targeted questions to missing_information_questions.\n"
            "2. Clearly distinguish preliminary AI estimates from verified engineering/physical test results. "
            "NEVER claim physical feasibility is lab-proven.\n"
            "3. Only include sections inside engineering_breakdown that are genuinely relevant to THIS gadget "
            "(for example, omit ai_architecture if no ML/AI is needed; omit mechanical_architecture details that do not apply).\n"
            f"4. Detect ALL applicable engineering domains dynamically from: {', '.join(ENGINEERING_DOMAINS)}.\n"
            "5. Respond strictly with a single valid JSON object inside ```json ... ```.\n\n"
            f"{project_context}\n\n"
            "CURATED REFERENCE KNOWLEDGE (cite real standards/principles; never invent part numbers or specs):\n"
            + ("\n".join(kb_lines) if kb_lines else "None")
        )

        req_block = json.dumps(requirements_overrides, indent=2) if requirements_overrides else "{}"
        artifact_block = "\n\n".join(extra_artifact_notes) if extra_artifact_notes else "None"

        user_prompt = (
            "Analyze the following gadget or hardware invention concept and produce a tailored JSON engineering blueprint.\n\n"
            f"GADGET CONCEPT:\n{idea_prompt.strip()}\n\n"
            f"EXISTING PRODUCT REFERENCES:\n{reference_product.strip() or 'None specified'}\n\n"
            f"USER-PROVIDED REQUIREMENT OVERRIDES:\n{req_block}\n\n"
            f"REFERENCE ARTIFACT CONTEXT:\n{artifact_block}\n\n"
            "Return a JSON object with these exact top-level keys:\n"
            "- \"title\": concise gadget engineering title (string)\n"
            "- \"idea_understanding\": object with keys:\n"
            "    purpose, problem_solved, target_users, operating_environment, main_functions (array),\n"
            "    size_weight, power, connectivity, performance, budget, safety, portability,\n"
            "    expected_lifetime, manufacturing_constraints, custom_requirements (object),\n"
            "    missing_information_questions (array of concise questions for unstated requirements)\n"
            "- \"detected_domains\": array of objects { \"domain\": one of allowed domains, \"relevance\": \"primary\"|\"secondary\", \"rationale\": string }\n"
            "- \"feasibility\": object with keys:\n"
            "    technical_feasibility (string), estimated_complexity (Low|Medium|High|Extreme with rationale),\n"
            "    available_technologies (array), technical_limitations (array), major_engineering_risks (array),\n"
            "    safety_concerns (array), development_difficulty (string), required_expertise (array),\n"
            "    prototype_possibilities (array), alternative_approaches (array),\n"
            "    verification_status (must be \"preliminary_ai_estimate_not_physically_tested\"),\n"
            "    verified_vs_estimated_note (string)\n"
            "- \"engineering_breakdown\": object containing ONLY relevant subset of these keys:\n"
            f"    {', '.join(BREAKDOWN_SECTIONS)}\n"
            "- \"design_alternatives\": array of objects { \"name\", \"summary\", \"pros\" (array), \"cons\" (array), \"estimated_complexity\", \"best_when\" }\n"
            "- \"development_roadmap\": array of objects { \"id\": \"stage_1\", \"stage\": string, \"title\": string, \"deliverables\" (array), \"domains\" (array), \"verification_gate\": string, \"status\": \"pending\" }\n"
            "- \"preliminary_component_categories\": array of objects { \"name\": string, \"subsystem\": string, \"notes\": string }\n"
        )
        return system_prompt, user_prompt

    @staticmethod
    def _normalize_analysis_payload(
        parsed: Dict[str, Any],
        fallback_title: str,
        requirements_overrides: Dict[str, Any],
    ) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]], Dict[str, Any], Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
        title = str(parsed.get("title") or fallback_title).strip()[:200]

        raw_req = parsed.get("idea_understanding") if isinstance(parsed.get("idea_understanding"), dict) else {}
        requirements_json: Dict[str, Any] = {
            "purpose": raw_req.get("purpose", "Not specified"),
            "problem_solved": raw_req.get("problem_solved", "Not specified"),
            "target_users": raw_req.get("target_users", "Not specified by user"),
            "operating_environment": raw_req.get("operating_environment", "Not specified by user"),
            "main_functions": raw_req.get("main_functions") if isinstance(raw_req.get("main_functions"), list) else [],
            "size_weight": raw_req.get("size_weight", "Not specified by user"),
            "power": raw_req.get("power", "Not specified by user"),
            "connectivity": raw_req.get("connectivity", "Not specified by user"),
            "performance": raw_req.get("performance", "Not specified by user"),
            "budget": raw_req.get("budget", "Not specified by user"),
            "safety": raw_req.get("safety", "Not specified by user"),
            "portability": raw_req.get("portability", "Not specified by user"),
            "expected_lifetime": raw_req.get("expected_lifetime", "Not specified by user"),
            "manufacturing_constraints": raw_req.get("manufacturing_constraints", "Not specified by user"),
            "custom_requirements": raw_req.get("custom_requirements")
            if isinstance(raw_req.get("custom_requirements"), dict)
            else {},
            "missing_information_questions": raw_req.get("missing_information_questions")
            if isinstance(raw_req.get("missing_information_questions"), list)
            else [],
        }
        for k, v in requirements_overrides.items():
            if v is not None and str(v).strip():
                requirements_json[k] = v

        raw_domains = parsed.get("detected_domains") if isinstance(parsed.get("detected_domains"), list) else []
        domains_json: List[Dict[str, Any]] = []
        for d in raw_domains:
            if isinstance(d, dict) and d.get("domain"):
                dom_name = str(d["domain"]).strip().lower()
                if dom_name in ENGINEERING_DOMAINS:
                    domains_json.append(
                        {
                            "domain": dom_name,
                            "relevance": str(d.get("relevance") or "primary"),
                            "rationale": str(d.get("rationale") or ""),
                        }
                    )

        raw_feas = parsed.get("feasibility") if isinstance(parsed.get("feasibility"), dict) else {}
        feasibility_json: Dict[str, Any] = {
            **raw_feas,
            "verification_status": "preliminary_ai_estimate_not_physically_tested",
            "verified_vs_estimated_note": str(
                raw_feas.get("verified_vs_estimated_note")
                or "Preliminary AI engineering estimate only; physical prototyping, simulation, and lab testing are still required."
            ),
        }

        raw_bd = parsed.get("engineering_breakdown") if isinstance(parsed.get("engineering_breakdown"), dict) else {}
        breakdown_json = {k: v for k, v in raw_bd.items() if k in BREAKDOWN_SECTIONS and v}
        if isinstance(parsed.get("preliminary_component_categories"), list):
            breakdown_json["_preliminary_component_categories"] = parsed["preliminary_component_categories"]

        alternatives_json = (
            [a for a in parsed.get("design_alternatives", []) if isinstance(a, dict)]
            if isinstance(parsed.get("design_alternatives"), list)
            else []
        )

        raw_roadmap = parsed.get("development_roadmap") if isinstance(parsed.get("development_roadmap"), list) else []
        roadmap_json: List[Dict[str, Any]] = []
        for idx, st in enumerate(raw_roadmap, start=1):
            if isinstance(st, dict):
                roadmap_json.append(
                    {
                        "id": str(st.get("id") or f"stage_{idx}"),
                        "stage": str(st.get("stage") or f"Stage {idx}"),
                        "title": str(st.get("title") or f"Engineering Stage {idx}"),
                        "deliverables": st.get("deliverables") if isinstance(st.get("deliverables"), list) else [],
                        "domains": st.get("domains") if isinstance(st.get("domains"), list) else [],
                        "verification_gate": str(st.get("verification_gate") or ""),
                        "status": str(st.get("status") or "pending"),
                    }
                )

        return (
            title,
            requirements_json,
            domains_json,
            feasibility_json,
            breakdown_json,
            alternatives_json,
            roadmap_json,
        )

    @staticmethod
    def _sync_project_architecture(
        db: Session,
        user: User,
        analysis: GadgetConceptAnalysis,
    ) -> None:
        if not analysis.project_id:
            return
        project = ProjectService.get_owned_project(db, analysis.project_id, user)
        project.architecture_json = {
            **project.architecture_json,
            "universal_gadget_engine": {
                "analysis_id": analysis.id,
                "revision": analysis.revision,
                "title": analysis.title,
                "detected_domains": analysis.domains_json,
                "requirements": analysis.requirements_json,
                "feasibility": analysis.feasibility_json,
                "breakdown": analysis.breakdown_json,
                "alternatives": analysis.alternatives_json,
                "roadmap": analysis.roadmap_json,
                "updated_at": utc_now().isoformat(),
            },
        }
        project.updated_at = utc_now()

    @staticmethod
    async def analyze_concept(
        db: Session,
        user: User,
        payload: GadgetAnalyzeRequest,
    ) -> GadgetAnalysisOut:
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Add an API key in backend/.env to run the Universal Gadget Engineering Engine.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )

        project_context = ProjectContextService.build_project_context_block(
            db=db,
            user=user,
            project_id=payload.project_id,
            query=payload.idea_prompt,
        )
        kb_entries = EngineeringKnowledgeService.find_relevant_for_prompt(
            db=db,
            query=f"{payload.idea_prompt} {payload.reference_product}",
            limit=6,
        )
        ai_attachments, stored_meta, artifact_notes = GadgetEngineService._collect_attachments(
            db, user, payload
        )
        system_prompt, user_prompt = GadgetEngineService._build_engine_prompts(
            idea_prompt=payload.idea_prompt,
            reference_product=payload.reference_product,
            requirements_overrides=payload.requirements_overrides,
            project_context=project_context,
            knowledge_entries=kb_entries,
            extra_artifact_notes=artifact_notes,
        )

        result = await provider.generate(
            AIRequest(
                prompt=user_prompt,
                system_prompt=system_prompt,
                attachments=ai_attachments,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            )
        )

        parsed = _extract_json_dict(result.content)
        if not parsed:
            raise ServiceUnavailableError(
                "AI provider did not return a valid structured Universal Gadget Engineering JSON blueprint.",
                code="AI_INVALID_RESPONSE",
                details={"provider": result.provider},
            )

        fallback_title = payload.title or payload.idea_prompt.strip().splitlines()[0][:80]
        (
            title,
            requirements_json,
            domains_json,
            feasibility_json,
            breakdown_json,
            alternatives_json,
            roadmap_json,
        ) = GadgetEngineService._normalize_analysis_payload(
            parsed, fallback_title, payload.requirements_overrides
        )

        # Create a linked Step 2 conversation for seamless follow-up discussions
        conv_detail = ConversationService.create_conversation(
            db,
            user,
            ConversationCreate(
                title=f"Engine: {title[:160]}",
                project_id=payload.project_id,
                expertise_level="intermediate",
            ),
        )
        conv = ConversationService.get_owned_conversation(db, conv_detail.id, user)
        MessageService.add_message(
            db=db,
            conversation=conv,
            role="user",
            content=payload.idea_prompt.strip(),
            action_type="structured_analysis",
        )
        readable_md = _format_breakdown_markdown(
            title=title,
            domains=domains_json,
            feasibility=feasibility_json,
            breakdown=breakdown_json,
            questions=requirements_json.get("missing_information_questions", []),
        )
        MessageService.add_message(
            db=db,
            conversation=conv,
            role="assistant",
            content=readable_md,
            action_type="structured_analysis",
            provider=result.provider,
            model=result.model,
            status="completed",
            usage_json=result.usage,
        )

        analysis = GadgetConceptAnalysis(
            user_id=user.id,
            project_id=payload.project_id,
            conversation_id=conv.id,
            title=title,
            idea_prompt=payload.idea_prompt.strip(),
            reference_product=payload.reference_product.strip(),
            attachments_json=stored_meta,
            requirements_json=requirements_json,
            domains_json=domains_json,
            feasibility_json=feasibility_json,
            breakdown_json=breakdown_json,
            alternatives_json=alternatives_json,
            roadmap_json=roadmap_json,
            provider=result.provider,
            model=result.model,
            revision=1,
        )
        db.add(analysis)
        db.flush()

        if payload.project_id:
            GadgetEngineService._sync_project_architecture(db, user, analysis)
            ProjectService._record_history(
                db=db,
                project_id=payload.project_id,
                actor_id=user.id,
                event_type="gadget_engine_analyzed",
                module_name="universal_gadget_engine",
                summary=f"Generated Universal Gadget Engineering blueprint '{title}' (rev {analysis.revision}).",
                payload={"analysis_id": analysis.id, "domains": [d["domain"] for d in domains_json]},
            )

        db.commit()
        db.refresh(analysis)
        return GadgetAnalysisOut.model_validate(analysis)

    @staticmethod
    async def update_requirements(
        db: Session,
        user: User,
        analysis_id: str,
        payload: RequirementsUpdateRequest,
    ) -> GadgetAnalysisOut:
        analysis = GadgetEngineService.get_owned_analysis(db, analysis_id, user)
        merged = {**analysis.requirements_json, **payload.requirements_json}
        analysis.requirements_json = merged
        analysis.updated_at = utc_now()

        if payload.reanalyze:
            settings = get_settings()
            provider = get_ai_provider(settings)
            if not provider.is_configured():
                raise ServiceUnavailableError(
                    "AI provider is not configured. Save requirements without reanalyze or configure an API key in backend/.env.",
                    code="AI_PROVIDER_NOT_CONFIGURED",
                    details={"provider": provider.provider_name, "hint": provider.setup_hint()},
                )
            project_context = ProjectContextService.build_project_context_block(
                db=db,
                user=user,
                project_id=analysis.project_id,
                query=analysis.idea_prompt,
            )
            kb_entries = EngineeringKnowledgeService.find_relevant_for_prompt(
                db=db,
                query=f"{analysis.idea_prompt} {json.dumps(merged)[:600]}",
                limit=6,
            )
            system_prompt, user_prompt = GadgetEngineService._build_engine_prompts(
                idea_prompt=analysis.idea_prompt,
                reference_product=analysis.reference_product,
                requirements_overrides=merged,
                project_context=project_context,
                knowledge_entries=kb_entries,
                extra_artifact_notes=[],
            )
            result = await provider.generate(
                AIRequest(
                    prompt=user_prompt,
                    system_prompt=system_prompt,
                    temperature=0.25,
                    max_tokens=4096,
                    timeout_seconds=settings.AI_TIMEOUT_SECONDS,
                )
            )
            parsed = _extract_json_dict(result.content)
            if not parsed:
                raise ServiceUnavailableError(
                    "AI provider did not return a valid structured reanalysis blueprint.",
                    code="AI_INVALID_RESPONSE",
                    details={"provider": result.provider},
                )
            (
                title,
                requirements_json,
                domains_json,
                feasibility_json,
                breakdown_json,
                alternatives_json,
                roadmap_json,
            ) = GadgetEngineService._normalize_analysis_payload(parsed, analysis.title, merged)
            analysis.title = title
            analysis.requirements_json = requirements_json
            analysis.domains_json = domains_json
            analysis.feasibility_json = feasibility_json
            analysis.breakdown_json = breakdown_json
            analysis.alternatives_json = alternatives_json
            analysis.roadmap_json = roadmap_json
            analysis.provider = result.provider
            analysis.model = result.model
            analysis.revision += 1

        GadgetEngineService._sync_project_architecture(db, user, analysis)
        if analysis.project_id:
            ProjectService._record_history(
                db=db,
                project_id=analysis.project_id,
                actor_id=user.id,
                event_type="requirements_updated",
                module_name="universal_gadget_engine",
                summary=f"Updated gadget requirements (rev {analysis.revision}, reanalyzed={payload.reanalyze}).",
                payload={"analysis_id": analysis.id, "reanalyze": payload.reanalyze},
            )
        db.commit()
        db.refresh(analysis)
        return GadgetAnalysisOut.model_validate(analysis)

    @staticmethod
    async def compare_alternatives(
        db: Session,
        user: User,
        analysis_id: str,
        payload: CompareAlternativesRequest,
    ) -> GadgetAnalysisOut:
        analysis = GadgetEngineService.get_owned_analysis(db, analysis_id, user)
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Configure an API key in backend/.env to compare design alternatives.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )

        extra_text = ", ".join(payload.extra_options) if payload.extra_options else "Auto-selected top architectures"
        prompt = (
            f"Compare architectural and component design alternatives for '{analysis.title}'.\n"
            f"Concept: {analysis.idea_prompt}\n"
            f"Requirements: {json.dumps(analysis.requirements_json)[:2000]}\n"
            f"Comparison Criteria: {payload.criteria}\n"
            f"Specific Options to Include: {extra_text}\n\n"
            "Respond strictly with JSON inside ```json ... ``` containing key \"design_alternatives\": "
            "an array of objects { \"name\", \"summary\", \"pros\" (array), \"cons\" (array), "
            "\"estimated_complexity\", \"power_impact\", \"cost_tier\", \"best_when\" }."
        )
        result = await provider.generate(
            AIRequest(
                prompt=prompt,
                system_prompt="You are BARBARIK AI's Universal Gadget Engineering Engine. Compare hardware design alternatives objectively without fabricating lab test data.",
                temperature=0.25,
                max_tokens=2048,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            )
        )
        parsed = _extract_json_dict(result.content)
        alts = parsed.get("design_alternatives")
        if not isinstance(alts, list) or not alts:
            raise ServiceUnavailableError(
                "AI provider returned an unexpected alternatives comparison format.",
                code="AI_INVALID_RESPONSE",
                details={"provider": result.provider},
            )
        analysis.alternatives_json = [a for a in alts if isinstance(a, dict)]
        analysis.updated_at = utc_now()
        GadgetEngineService._sync_project_architecture(db, user, analysis)
        db.commit()
        db.refresh(analysis)
        return GadgetAnalysisOut.model_validate(analysis)

    @staticmethod
    def update_roadmap(
        db: Session,
        user: User,
        analysis_id: str,
        payload: RoadmapUpdateRequest,
    ) -> GadgetAnalysisOut:
        analysis = GadgetEngineService.get_owned_analysis(db, analysis_id, user)
        analysis.roadmap_json = [stage.model_dump() for stage in payload.stages]
        analysis.updated_at = utc_now()
        GadgetEngineService._sync_project_architecture(db, user, analysis)
        if analysis.project_id:
            completed = sum(1 for s in payload.stages if s.status == "completed")
            ProjectService._record_history(
                db=db,
                project_id=analysis.project_id,
                actor_id=user.id,
                event_type="roadmap_progressed",
                module_name="universal_gadget_engine",
                summary=f"Updated roadmap progress ({completed}/{len(payload.stages)} stages completed).",
                payload={"analysis_id": analysis.id},
            )
        db.commit()
        db.refresh(analysis)
        return GadgetAnalysisOut.model_validate(analysis)

    @staticmethod
    def create_project_from_analysis(
        db: Session,
        user: User,
        analysis_id: str,
        payload: CreateProjectFromAnalysisRequest,
    ) -> ProjectDetailOut:
        analysis = GadgetEngineService.get_owned_analysis(db, analysis_id, user)
        if analysis.project_id:
            return ProjectService.get_project_detail(db, analysis.project_id, user)

        project_name = (payload.name or analysis.title).strip()[:160]
        created = ProjectService.create_project(
            db,
            user,
            ProjectCreate(
                name=project_name,
                description=analysis.idea_prompt[:8000],
                category=payload.category,
                status="architecture",
                specifications_json={
                    "requirements": analysis.requirements_json,
                    "detected_domains": [d.get("domain") for d in analysis.domains_json],
                },
                architecture_json={
                    "universal_gadget_engine": {
                        "analysis_id": analysis.id,
                        "revision": analysis.revision,
                        "title": analysis.title,
                        "detected_domains": analysis.domains_json,
                        "requirements": analysis.requirements_json,
                        "feasibility": analysis.feasibility_json,
                        "breakdown": analysis.breakdown_json,
                        "alternatives": analysis.alternatives_json,
                        "roadmap": analysis.roadmap_json,
                    }
                },
            ),
        )

        analysis.project_id = created.id
        if analysis.conversation_id:
            conv = db.scalar(select(Conversation).where(Conversation.id == analysis.conversation_id))
            if conv and conv.user_id == user.id:
                conv.project_id = created.id

        # Seed durable ProjectMemory entries from structured analysis
        MemoryService.create_memory(
            db,
            user,
            created.id,
            ProjectMemoryCreate(
                memory_type="gadget_idea",
                title=f"Core Concept: {analysis.title}",
                content=f"Purpose: {analysis.requirements_json.get('purpose', analysis.idea_prompt[:500])}",
                importance=5,
                tags=["universal-engine", "concept"],
                source_conversation_id=analysis.conversation_id,
            ),
        )
        if analysis.requirements_json.get("budget") and "Not specified" not in str(
            analysis.requirements_json.get("budget")
        ):
            MemoryService.create_memory(
                db,
                user,
                created.id,
                ProjectMemoryCreate(
                    memory_type="budget_constraint",
                    title="Target Budget Constraint",
                    content=str(analysis.requirements_json["budget"]),
                    importance=4,
                    tags=["budget"],
                    source_conversation_id=analysis.conversation_id,
                ),
            )

        if payload.include_preliminary_components:
            cats = analysis.breakdown_json.get("_preliminary_component_categories") or []
            if isinstance(cats, list):
                for comp in cats[:8]:
                    if isinstance(comp, dict) and comp.get("name"):
                        ProjectService.add_component(
                            db,
                            created.id,
                            user,
                            ProjectComponentCreate(
                                name=str(comp["name"])[:160],
                                subsystem=str(comp.get("subsystem") or "general")[:80],
                                quantity=1,
                                notes=str(comp.get("notes") or "Preliminary category suggested by Universal Gadget Engine"),
                            ),
                        )

        ProjectService._record_history(
            db=db,
            project_id=created.id,
            actor_id=user.id,
            event_type="project_generated_from_engine",
            module_name="universal_gadget_engine",
            summary=f"Created project from Universal Gadget Engine blueprint (rev {analysis.revision}).",
            payload={"analysis_id": analysis.id},
        )
        db.commit()
        return ProjectService.get_project_detail(db, created.id, user)

    @staticmethod
    async def follow_up_chat(
        db: Session,
        user: User,
        analysis_id: str,
        payload: FollowUpChatRequest,
    ) -> ChatSendResponse:
        analysis = GadgetEngineService.get_owned_analysis(db, analysis_id, user)
        if not analysis.conversation_id:
            conv_detail = ConversationService.create_conversation(
                db,
                user,
                ConversationCreate(
                    title=f"Engine: {analysis.title[:160]}",
                    project_id=analysis.project_id,
                    expertise_level="intermediate",
                ),
            )
            analysis.conversation_id = conv_detail.id
            db.commit()

        domain_str = ", ".join(d.get("domain", "") for d in analysis.domains_json)
        excerpt = (
            f"Active Gadget Blueprint: {analysis.title}\n"
            f"Domains: {domain_str}\n"
            f"Requirements: {json.dumps(analysis.requirements_json)[:1500]}"
        )
        return await ChatService.send_message(
            db=db,
            user=user,
            conversation_id=analysis.conversation_id,
            payload=ChatSendRequest(
                content=payload.content,
                action_type="chat",
                target_text=excerpt,
            ),
        )
