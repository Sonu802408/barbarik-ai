from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import ChatSendResponse
from app.schemas.gadget_engine import (
    CompareAlternativesRequest,
    CreateProjectFromAnalysisRequest,
    FollowUpChatRequest,
    GadgetAnalysisListResponse,
    GadgetAnalysisOut,
    GadgetAnalyzeRequest,
    KnowledgeEntryCreate,
    KnowledgeEntryOut,
    KnowledgeListResponse,
    RequirementsUpdateRequest,
    RoadmapUpdateRequest,
)
from app.schemas.project import ProjectDetailOut
from app.services.gadget_engine_service import GadgetEngineService
from app.services.knowledge_service import EngineeringKnowledgeService

router = APIRouter(prefix="/gadget-engine", tags=["Universal Gadget Engineering Engine"])


@router.post(
    "/analyze",
    response_model=GadgetAnalysisOut,
    status_code=status.HTTP_201_CREATED,
    summary="Analyze any gadget concept with multimodal input, domain detection, feasibility & breakdown",
)
async def analyze_gadget_concept(
    payload: GadgetAnalyzeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GadgetAnalysisOut:
    return await GadgetEngineService.analyze_concept(db, current_user, payload)


@router.get(
    "/analyses",
    response_model=GadgetAnalysisListResponse,
    summary="List Universal Gadget Engineering analyses for the authenticated user",
)
def list_gadget_analyses(
    project_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GadgetAnalysisListResponse:
    return GadgetEngineService.list_analyses(db, current_user, project_id=project_id)


@router.get(
    "/analyses/{analysis_id}",
    response_model=GadgetAnalysisOut,
    summary="Retrieve a specific Universal Gadget Engineering analysis",
)
def get_gadget_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GadgetAnalysisOut:
    record = GadgetEngineService.get_owned_analysis(db, analysis_id, current_user)
    return GadgetAnalysisOut.model_validate(record)


@router.patch(
    "/analyses/{analysis_id}/requirements",
    response_model=GadgetAnalysisOut,
    summary="Edit extracted requirements and optionally reanalyze the gadget concept",
)
async def update_gadget_requirements(
    analysis_id: str,
    payload: RequirementsUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GadgetAnalysisOut:
    return await GadgetEngineService.update_requirements(db, current_user, analysis_id, payload)


@router.post(
    "/analyses/{analysis_id}/compare",
    response_model=GadgetAnalysisOut,
    summary="Compare design alternatives using the live AI provider",
)
async def compare_gadget_alternatives(
    analysis_id: str,
    payload: CompareAlternativesRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GadgetAnalysisOut:
    return await GadgetEngineService.compare_alternatives(db, current_user, analysis_id, payload)


@router.patch(
    "/analyses/{analysis_id}/roadmap",
    response_model=GadgetAnalysisOut,
    summary="Update development roadmap stage statuses and progress",
)
def update_gadget_roadmap(
    analysis_id: str,
    payload: RoadmapUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GadgetAnalysisOut:
    return GadgetEngineService.update_roadmap(db, current_user, analysis_id, payload)


@router.post(
    "/analyses/{analysis_id}/create-project",
    response_model=ProjectDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a full BARBARIK AI engineering project from a gadget analysis",
)
def create_project_from_analysis(
    analysis_id: str,
    payload: CreateProjectFromAnalysisRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectDetailOut:
    return GadgetEngineService.create_project_from_analysis(db, current_user, analysis_id, payload)


@router.post(
    "/analyses/{analysis_id}/follow-up",
    response_model=ChatSendResponse,
    summary="Send a follow-up engineering question inside the analysis conversation",
)
async def follow_up_gadget_chat(
    analysis_id: str,
    payload: FollowUpChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSendResponse:
    return await GadgetEngineService.follow_up_chat(db, current_user, analysis_id, payload)


@router.get(
    "/knowledge",
    response_model=KnowledgeListResponse,
    summary="Search curated and verified engineering knowledge entries",
)
def list_engineering_knowledge(
    entry_type: Optional[str] = Query(default=None),
    domain: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KnowledgeListResponse:
    return EngineeringKnowledgeService.list_entries(
        db=db,
        entry_type=entry_type,
        domain=domain,
        search=search,
    )


@router.post(
    "/knowledge",
    response_model=KnowledgeEntryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add a source-attributed engineering knowledge entry",
)
def create_engineering_knowledge(
    payload: KnowledgeEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KnowledgeEntryOut:
    return EngineeringKnowledgeService.create_entry(db, current_user, payload)
