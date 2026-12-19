from typing import Optional

from fastapi import APIRouter, Cookie, Depends, Header, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import (
    ChatSendRequest,
    ChatSendResponse,
    ConversationCreate,
    ConversationDetailOut,
    ConversationListResponse,
    ConversationSummaryOut,
    ConversationUpdate,
    EngineeringAnalysisRequest,
)
from app.schemas.common import MessageResponse
from app.services.chat_service import ChatService
from app.services.conversation_service import ConversationService
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/chat", tags=["AI Brain & Conversations"])


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    summary="List or search AI engineering conversations",
)
def list_conversations(
    project_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationListResponse:
    return ConversationService.list_conversations(
        db=db,
        user=current_user,
        project_id=project_id,
        search=search,
    )


@router.post(
    "/conversations",
    response_model=ConversationDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new engineering conversation",
)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationDetailOut:
    return ConversationService.create_conversation(db, current_user, payload)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailOut,
    summary="Retrieve conversation details and ordered message history",
)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationDetailOut:
    return ConversationService.get_conversation_detail(db, conversation_id, current_user)


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationSummaryOut,
    summary="Rename conversation, change expertise level, or bind to a project",
)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationSummaryOut:
    return ConversationService.update_conversation(db, conversation_id, current_user, payload)


@router.delete(
    "/conversations/{conversation_id}",
    response_model=MessageResponse,
    summary="Delete a conversation and its messages",
)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    ConversationService.delete_conversation(db, conversation_id, current_user)
    return MessageResponse(message="Conversation deleted successfully.")


@router.delete(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationDetailOut,
    summary="Clear messages inside a conversation while keeping the thread",
)
def clear_conversation_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationDetailOut:
    return ConversationService.clear_messages(db, conversation_id, current_user)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ChatSendResponse,
    summary="Send a message or engineering chat action (non-streaming)",
)
async def send_message(
    conversation_id: str,
    payload: ChatSendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSendResponse:
    return await ChatService.send_message(db, current_user, conversation_id, payload)


@router.post(
    "/conversations/{conversation_id}/stream",
    summary="Stream AI engineering response over Server-Sent Events (SSE)",
)
def stream_message(
    conversation_id: str,
    payload: ChatSendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    generator = ChatService.prepare_stream(db, current_user, conversation_id, payload)
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/conversations/{conversation_id}/regenerate",
    response_model=ChatSendResponse,
    summary="Regenerate the latest assistant response in this conversation",
)
async def regenerate_response(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSendResponse:
    return await ChatService.regenerate_last_response(db, current_user, conversation_id)


@router.post(
    "/conversations/{conversation_id}/analyze",
    response_model=ChatSendResponse,
    summary="Run the 12-stage Engineering Reasoning Pipeline for a gadget concept",
)
async def analyze_concept(
    conversation_id: str,
    payload: EngineeringAnalysisRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSendResponse:
    return await ChatService.run_structured_analysis(db, current_user, conversation_id, payload)


@router.get(
    "/workspaces/{workspace_id}/files",
    summary="List files inside an AI agent workspace and issue a preview token",
)
def list_workspace_files(
    workspace_id: str,
    path: str = Query(default="."),
    current_user: User = Depends(get_current_user),
) -> dict:
    listing = WorkspaceService.list_files(current_user.id, workspace_id, path)
    listing["preview_token"] = WorkspaceService.create_preview_token(current_user.id, workspace_id)
    return listing


@router.get(
    "/workspaces/{workspace_id}/files/{file_path:path}",
    summary="Read a text/code file from an AI agent workspace",
)
def read_workspace_file(
    workspace_id: str,
    file_path: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    return WorkspaceService.read_file(current_user.id, workspace_id, file_path, start_line=1, end_line=1000)


@router.get(
    "/workspaces/{workspace_id}/preview/{file_path:path}",
    summary="Serve a live website or asset directly from an AI agent workspace",
)
def preview_workspace_file(
    workspace_id: str,
    file_path: str,
    response: Response,
    token: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    barbarik_ws_preview: Optional[str] = Cookie(default=None),
) -> Response:
    user_id: Optional[str] = None
    active_token: Optional[str] = None

    if token:
        user_id = WorkspaceService.verify_preview_token(token, workspace_id)
        active_token = token
    elif barbarik_ws_preview:
        user_id = WorkspaceService.verify_preview_token(barbarik_ws_preview, workspace_id)
    elif authorization and authorization.lower().startswith("bearer "):
        try:
            payload = decode_access_token(authorization.split(" ", 1)[1].strip())
            user_id = str(payload.get("sub") or "")
        except Exception as exc:
            raise UnauthorizedError("Invalid authorization token for workspace preview.") from exc

    if not user_id:
        raise UnauthorizedError("Authentication token is required to preview workspace files.")

    content_bytes, mime_type = WorkspaceService.read_preview_file(user_id, workspace_id, file_path)
    out = Response(content=content_bytes, media_type=mime_type)
    if active_token:
        out.set_cookie(
            key="barbarik_ws_preview",
            value=active_token,
            httponly=True,
            samesite="lax",
            path=f"/api/v1/chat/workspaces/{workspace_id}/preview",
        )
    return out
