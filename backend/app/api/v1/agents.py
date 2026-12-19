from typing import List, Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.agents import (
    AgentActionRequest,
    AgentApprovalDecisionRequest,
    AgentApprovalOut,
    AgentDefinitionOut,
    AgentToolPermissionTestRequest,
    AgentWorkflowRunDetailOut,
    AgentWorkflowRunOut,
    AgentWorkflowStartRequest,
)
from app.services.agent_orchestrator_service import AgentOrchestratorService

router = APIRouter(prefix="/agents", tags=["Multi-Agent AI Engineering System"])


@router.get("/definitions", response_model=List[AgentDefinitionOut])
def list_agent_definitions(current_user: User = Depends(get_current_user)) -> List[AgentDefinitionOut]:
    return [AgentDefinitionOut(**d) for d in AgentOrchestratorService.list_agents()]


@router.post("/permissions/check")
def check_agent_tool_permission(
    payload: AgentToolPermissionTestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return AgentOrchestratorService.check_tool_permission(db, current_user, payload)


@router.get("/runs", response_model=List[AgentWorkflowRunOut])
def list_agent_runs(
    project_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[AgentWorkflowRunOut]:
    return AgentOrchestratorService.list_runs(db, current_user, project_id=project_id)


@router.post("/runs", response_model=AgentWorkflowRunDetailOut, status_code=status.HTTP_201_CREATED)
async def start_agent_workflow(
    payload: AgentWorkflowStartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentWorkflowRunDetailOut:
    return await AgentOrchestratorService.start_workflow(db, current_user, payload)


@router.get("/runs/{run_id}", response_model=AgentWorkflowRunDetailOut)
def get_agent_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentWorkflowRunDetailOut:
    return AgentOrchestratorService.get_run_detail(db, current_user, run_id)


@router.post("/runs/{run_id}/cancel", response_model=AgentWorkflowRunDetailOut)
def cancel_agent_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentWorkflowRunDetailOut:
    return AgentOrchestratorService.cancel_run(db, current_user, run_id)


@router.post("/runs/{run_id}/request-approval", response_model=AgentApprovalOut, status_code=status.HTTP_201_CREATED)
def request_gated_action(
    run_id: str,
    payload: AgentActionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentApprovalOut:
    return AgentOrchestratorService.request_gated_action(db, current_user, run_id, payload)


@router.post("/approvals/{approval_id}/decide", response_model=AgentApprovalOut)
def decide_agent_approval(
    approval_id: str,
    payload: AgentApprovalDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentApprovalOut:
    return AgentOrchestratorService.decide_approval(db, current_user, approval_id, payload)
