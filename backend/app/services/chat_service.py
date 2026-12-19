import asyncio
import json
from typing import AsyncIterator

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import BarbarikError, ServiceUnavailableError, ValidationError
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import get_ai_provider
from app.models.ai_brain import ChatMessage
from app.models.user import User
from app.schemas.chat import (
    ChatActionType,
    ChatSendRequest,
    ChatSendResponse,
    ConversationSummaryOut,
    EngineeringAnalysisRequest,
    ExpertiseLevel,
)
from app.services.agent_brain_service import AgentBrainService
from app.services.conversation_service import ConversationService
from app.services.engineering_analysis_service import EngineeringAnalysisService
from app.services.message_service import MessageService
from app.services.project_context_service import ProjectContextService
from app.services.project_service import ProjectService
from app.services.workspace_service import WorkspaceService


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


class ChatService:
    """Orchestrates project-aware conversations, streaming, regeneration, and 12-stage reasoning."""

    @staticmethod
    def _compose_user_prompt(payload: ChatSendRequest) -> str:
        if payload.target_text and payload.target_text.strip():
            return f"{payload.content.strip()}\n\nReference Excerpt:\n{payload.target_text.strip()}"
        return payload.content.strip()

    @staticmethod
    def _stage_attachments(
        user_id: str,
        workspace_id: str,
        payload: ChatSendRequest,
        prompt_text: str,
    ) -> tuple[str, list[dict[str, str]]]:
        """Save uploaded files to workspace/uploads and return (augmented_prompt, image_attachments)."""
        if not payload.attachments:
            return prompt_text, []
        image_atts: list[dict[str, str]] = []
        staged_notes: list[str] = []
        for att in payload.attachments[:4]:
            saved = WorkspaceService.write_binary_attachment(
                user_id=user_id,
                workspace_id=workspace_id,
                filename=att.filename,
                base64_data=att.base64_data,
            )
            staged_notes.append(f"- `{saved['path']}` ({att.mime_type}, {saved['bytes_written']} bytes)")
            if att.mime_type.startswith("image/"):
                image_atts.append(
                    {
                        "filename": att.filename,
                        "mime_type": att.mime_type,
                        "base64_data": att.base64_data,
                    }
                )
        augmented = (
            f"{prompt_text}\n\n[Attached Files in Workspace]:\n" + "\n".join(staged_notes)
        )
        return augmented, image_atts

    @staticmethod
    async def send_message(
        db: Session,
        user: User,
        conversation_id: str,
        payload: ChatSendRequest,
    ) -> ChatSendResponse:
        conv = ConversationService.get_owned_conversation(db, conversation_id, user, with_messages=True)
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Add an API key in backend/.env to enable live AI chat.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )

        effective_prompt = ChatService._compose_user_prompt(payload)
        workspace_id = WorkspaceService.resolve_workspace_id(conv.project_id, conv.id)
        effective_prompt, image_atts = ChatService._stage_attachments(
            user.id, workspace_id, payload, effective_prompt
        )
        context_block = ProjectContextService.build_project_context_block(
            db=db,
            user=user,
            project_id=conv.project_id,
            query=effective_prompt,
            exclude_conversation_id=conv.id,
        )
        if payload.agent_mode:
            system_prompt = EngineeringAnalysisService.build_agent_system_prompt(
                expertise_level=conv.expertise_level,  # type: ignore[arg-type]
                project_context_block=context_block,
                action_type=payload.action_type,
                workspace_id=workspace_id,
            )
        else:
            system_prompt = EngineeringAnalysisService.build_system_prompt(
                expertise_level=conv.expertise_level,  # type: ignore[arg-type]
                project_context_block=context_block,
                action_type=payload.action_type,
            )

        prior_turns = MessageService.get_recent_turns(db, conv.id, limit=14)
        user_msg = MessageService.add_message(
            db=db,
            conversation=conv,
            role="user",
            content=effective_prompt,
            action_type=payload.action_type,
        )
        db.commit()
        db.refresh(user_msg)

        analysis_payload: dict = {}
        if payload.agent_mode:
            final_data: dict = {}
            async for evt in AgentBrainService.run_agent_stream(
                db=db,
                user=user,
                conv=conv,
                provider=provider,
                system_prompt=system_prompt,
                history_turns=prior_turns,
                user_prompt=effective_prompt,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
                workspace_id=workspace_id,
                attachments=image_atts,
            ):
                if evt["type"] == "final":
                    final_data = evt["data"]
            res_content = str(final_data.get("content") or "")
            res_provider = str(final_data.get("provider") or provider.provider_name)
            res_model = str(final_data.get("model") or provider.default_model())
            res_usage = final_data.get("usage") or {}
            if final_data.get("agent_trace"):
                analysis_payload = {"agent_trace": final_data["agent_trace"]}
        else:
            turns_with_latest = prior_turns + [{"role": "user", "content": effective_prompt}]
            result = await provider.generate(
                AIRequest(
                    prompt=effective_prompt,
                    system_prompt=system_prompt,
                    messages=turns_with_latest,
                    attachments=image_atts,
                    temperature=payload.temperature,
                    max_tokens=payload.max_tokens,
                    timeout_seconds=settings.AI_TIMEOUT_SECONDS,
                )
            )
            res_content = result.content
            res_provider = result.provider
            res_model = result.model
            res_usage = result.usage

        assistant_msg = MessageService.add_message(
            db=db,
            conversation=conv,
            role="assistant",
            content=res_content,
            action_type=payload.action_type,
            provider=res_provider,
            model=res_model,
            status="completed",
            usage_json=res_usage,
            analysis_json=analysis_payload,
        )
        if conv.project_id:
            ProjectService._record_history(
                db=db,
                project_id=conv.project_id,
                actor_id=user.id,
                event_type="ai_chat_turn",
                module_name="ai_brain",
                summary=f"AI Brain ({payload.action_type}) responded via {res_provider} ({res_model}).",
                payload={"conversation_id": conv.id, "action_type": payload.action_type},
            )
        db.commit()
        db.refresh(assistant_msg)
        db.refresh(conv)

        msg_count = db.scalar(
            select(func.count(ChatMessage.id)).where(ChatMessage.conversation_id == conv.id)
        ) or 0
        summary = ConversationSummaryOut(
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
        return ChatSendResponse(
            conversation=summary,
            user_message=MessageService.to_out(user_msg),
            assistant_message=MessageService.to_out(assistant_msg),
        )

    @staticmethod
    def prepare_stream(
        db: Session,
        user: User,
        conversation_id: str,
        payload: ChatSendRequest,
    ) -> AsyncIterator[str]:
        conv = ConversationService.get_owned_conversation(db, conversation_id, user, with_messages=True)
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Add an API key in backend/.env to enable live AI chat.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )
        return ChatService._stream_generator(db, user, conv, payload, settings, provider)

    @staticmethod
    async def _stream_generator(
        db: Session,
        user: User,
        conv,
        payload: ChatSendRequest,
        settings,
        provider,
    ) -> AsyncIterator[str]:

        effective_prompt = ChatService._compose_user_prompt(payload)
        workspace_id = WorkspaceService.resolve_workspace_id(conv.project_id, conv.id)
        effective_prompt, image_atts = ChatService._stage_attachments(
            user.id, workspace_id, payload, effective_prompt
        )
        context_block = ProjectContextService.build_project_context_block(
            db=db,
            user=user,
            project_id=conv.project_id,
            query=effective_prompt,
            exclude_conversation_id=conv.id,
        )
        if payload.agent_mode:
            system_prompt = EngineeringAnalysisService.build_agent_system_prompt(
                expertise_level=conv.expertise_level,  # type: ignore[arg-type]
                project_context_block=context_block,
                action_type=payload.action_type,
                workspace_id=workspace_id,
            )
        else:
            system_prompt = EngineeringAnalysisService.build_system_prompt(
                expertise_level=conv.expertise_level,  # type: ignore[arg-type]
                project_context_block=context_block,
                action_type=payload.action_type,
            )
        prior_turns = MessageService.get_recent_turns(db, conv.id, limit=14)
        user_msg = MessageService.add_message(
            db=db,
            conversation=conv,
            role="user",
            content=effective_prompt,
            action_type=payload.action_type,
        )
        db.commit()
        db.refresh(user_msg)

        yield _sse_event(
            "user_message",
            MessageService.to_out(user_msg).model_dump(mode="json"),
        )

        turns_with_latest = prior_turns + [{"role": "user", "content": effective_prompt}]
        collected: list[str] = []
        final_provider = provider.provider_name
        final_model = provider.default_model()
        final_usage: dict = {}
        analysis_payload: dict = {}

        try:
            if payload.agent_mode:
                async for evt in AgentBrainService.run_agent_stream(
                    db=db,
                    user=user,
                    conv=conv,
                    provider=provider,
                    system_prompt=system_prompt,
                    history_turns=prior_turns,
                    user_prompt=effective_prompt,
                    temperature=payload.temperature,
                    max_tokens=payload.max_tokens,
                    timeout_seconds=settings.AI_TIMEOUT_SECONDS,
                    workspace_id=workspace_id,
                    attachments=image_atts,
                ):
                    etype = evt["type"]
                    edata = evt["data"]
                    if etype in {"status", "plan", "tool_call", "tool_result"}:
                        yield _sse_event(etype, edata)
                    elif etype == "token":
                        delta = edata.get("delta") or ""
                        if delta:
                            collected.append(delta)
                            yield _sse_event("token", edata)
                    elif etype == "final":
                        final_provider = str(edata.get("provider") or final_provider)
                        final_model = str(edata.get("model") or final_model)
                        final_usage = edata.get("usage") or {}
                        if edata.get("agent_trace"):
                            analysis_payload = {"agent_trace": edata["agent_trace"]}
            else:
                async for chunk in provider.stream(
                    AIRequest(
                        prompt=effective_prompt,
                        system_prompt=system_prompt,
                        messages=turns_with_latest,
                        attachments=image_atts,
                        temperature=payload.temperature,
                        max_tokens=payload.max_tokens,
                        timeout_seconds=settings.AI_TIMEOUT_SECONDS,
                    )
                ):
                    if chunk.provider:
                        final_provider = chunk.provider
                    if chunk.model:
                        final_model = chunk.model
                    if chunk.usage:
                        final_usage = chunk.usage
                    if chunk.delta:
                        collected.append(chunk.delta)
                        yield _sse_event(
                            "token",
                            {"delta": chunk.delta, "provider": final_provider, "model": final_model},
                        )
        except BarbarikError as exc:
            yield _sse_event(
                "error",
                {"code": exc.code, "message": exc.message, "details": exc.details},
            )
            return
        except (asyncio.CancelledError, GeneratorExit, Exception):
            if collected:
                # Preserve partial stream if aborted or interrupted mid-generation
                MessageService.add_message(
                    db=db,
                    conversation=conv,
                    role="assistant",
                    content="".join(collected),
                    action_type=payload.action_type,
                    provider=final_provider,
                    model=final_model,
                    status="stopped",
                    usage_json=final_usage,
                )
                db.commit()
            raise

        full_text = "".join(collected).strip()
        if not full_text:
            yield _sse_event(
                "error",
                {
                    "code": "AI_EMPTY_RESPONSE",
                    "message": "The AI provider completed without returning text.",
                    "details": {},
                },
            )
            return

        assistant_msg = MessageService.add_message(
            db=db,
            conversation=conv,
            role="assistant",
            content=full_text,
            action_type=payload.action_type,
            provider=final_provider,
            model=final_model,
            status="completed",
            usage_json=final_usage,
            analysis_json=analysis_payload,
        )
        if conv.project_id:
            ProjectService._record_history(
                db=db,
                project_id=conv.project_id,
                actor_id=user.id,
                event_type="ai_chat_turn",
                module_name="ai_brain",
                summary=f"AI Brain ({payload.action_type}) streamed via {final_provider} ({final_model}).",
                payload={"conversation_id": conv.id, "action_type": payload.action_type},
            )
        db.commit()
        db.refresh(assistant_msg)
        yield _sse_event(
            "done",
            MessageService.to_out(assistant_msg).model_dump(mode="json"),
        )

    @staticmethod
    async def regenerate_last_response(
        db: Session,
        user: User,
        conversation_id: str,
    ) -> ChatSendResponse:
        conv = ConversationService.get_owned_conversation(db, conversation_id, user, with_messages=True)
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Add an API key in backend/.env to regenerate responses.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )

        last_user, last_assistant = MessageService.get_latest_user_and_assistant(db, conv.id)
        if last_user is None:
            raise ValidationError("No user prompt found in this conversation to regenerate.")

        if last_assistant is not None:
            db.delete(last_assistant)
            db.commit()

        context_block = ProjectContextService.build_project_context_block(
            db=db,
            user=user,
            project_id=conv.project_id,
            query=last_user.content,
            exclude_conversation_id=conv.id,
        )
        action_type: ChatActionType = (
            last_user.action_type if last_user.action_type else "chat"  # type: ignore[assignment]
        )
        expertise: ExpertiseLevel = conv.expertise_level  # type: ignore[assignment]
        system_prompt = EngineeringAnalysisService.build_system_prompt(
            expertise_level=expertise,
            project_context_block=context_block,
            action_type=action_type,
        )

        turns = MessageService.get_recent_turns(db, conv.id, limit=14)
        result = await provider.generate(
            AIRequest(
                prompt=last_user.content,
                system_prompt=system_prompt,
                messages=turns,
                temperature=0.35,
                max_tokens=2048,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            )
        )

        assistant_msg = MessageService.add_message(
            db=db,
            conversation=conv,
            role="assistant",
            content=result.content,
            action_type=action_type,
            provider=result.provider,
            model=result.model,
            status="completed",
            usage_json=result.usage,
        )
        db.commit()
        db.refresh(assistant_msg)
        db.refresh(conv)

        summary = ConversationSummaryOut(
            id=conv.id,
            user_id=conv.user_id,
            project_id=conv.project_id,
            title=conv.title,
            expertise_level=conv.expertise_level,
            summary=conv.summary,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=len(conv.messages),
        )
        return ChatSendResponse(
            conversation=summary,
            user_message=MessageService.to_out(last_user),
            assistant_message=MessageService.to_out(assistant_msg),
        )

    @staticmethod
    async def run_structured_analysis(
        db: Session,
        user: User,
        conversation_id: str,
        payload: EngineeringAnalysisRequest,
    ) -> ChatSendResponse:
        conv = ConversationService.get_owned_conversation(db, conversation_id, user, with_messages=True)
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Add an API key in backend/.env to run the 12-stage reasoning pipeline.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )

        context_block = ProjectContextService.build_project_context_block(
            db=db,
            user=user,
            project_id=conv.project_id,
            query=payload.idea_prompt,
            exclude_conversation_id=conv.id,
        )
        system_prompt = EngineeringAnalysisService.build_system_prompt(
            expertise_level=conv.expertise_level,  # type: ignore[arg-type]
            project_context_block=context_block,
            action_type="structured_analysis",
        )
        analysis_prompt = EngineeringAnalysisService.build_12_stage_prompt(payload.idea_prompt)

        user_msg = MessageService.add_message(
            db=db,
            conversation=conv,
            role="user",
            content=payload.idea_prompt.strip(),
            action_type="structured_analysis",
        )
        db.commit()
        db.refresh(user_msg)

        result = await provider.generate(
            AIRequest(
                prompt=analysis_prompt,
                system_prompt=system_prompt,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            )
        )

        readable, parsed_json = EngineeringAnalysisService.parse_12_stage_response(result.content)
        assistant_msg = MessageService.add_message(
            db=db,
            conversation=conv,
            role="assistant",
            content=readable,
            action_type="structured_analysis",
            provider=result.provider,
            model=result.model,
            status="completed",
            usage_json=result.usage,
            analysis_json=parsed_json,
        )

        if conv.project_id:
            project = ProjectService.get_owned_project(db, conv.project_id, user)
            if parsed_json:
                project.specifications_json = {
                    **project.specifications_json,
                    "ai_brain_12_stage": parsed_json,
                }
            ProjectService._record_history(
                db=db,
                project_id=conv.project_id,
                actor_id=user.id,
                event_type="engineering_analysis_completed",
                module_name="ai_brain",
                summary=f"Completed 12-stage Engineering Reasoning Pipeline via {result.provider}.",
                payload={"conversation_id": conv.id, "structured_keys": list(parsed_json.keys())},
            )

        db.commit()
        db.refresh(assistant_msg)
        db.refresh(conv)

        summary = ConversationSummaryOut(
            id=conv.id,
            user_id=conv.user_id,
            project_id=conv.project_id,
            title=conv.title,
            expertise_level=conv.expertise_level,
            summary=conv.summary,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=len(conv.messages),
        )
        return ChatSendResponse(
            conversation=summary,
            user_message=MessageService.to_out(user_msg),
            assistant_message=MessageService.to_out(assistant_msg),
        )
