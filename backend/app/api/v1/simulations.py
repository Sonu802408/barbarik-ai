from typing import Optional

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.simulation import (
    SimulationAiExplainRequest,
    SimulationAiRecommendRequest,
    SimulationCompareRequest,
    SimulationCompareResponse,
    SimulationCreateRequest,
    SimulationExportRequest,
    SimulationListResponse,
    SimulationRunOut,
)
from app.services.simulation_service import SimulationService

router = APIRouter(prefix="/simulations", tags=["Engineering Simulation Lab"])


@router.get("/capabilities")
def get_simulation_capabilities(current_user: User = Depends(get_current_user)) -> dict:
    return SimulationService.get_capabilities()


@router.get("/runs", response_model=SimulationListResponse)
def list_simulation_runs(
    project_id: Optional[str] = None,
    domain: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationListResponse:
    return SimulationService.list_runs(db, current_user, project_id=project_id, domain=domain, status=status_filter)


@router.post("/runs", response_model=SimulationRunOut, status_code=status.HTTP_201_CREATED)
def create_and_run_simulation(
    payload: SimulationCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationRunOut:
    return SimulationService.create_and_run(db, current_user, payload)


@router.get("/runs/{run_id}", response_model=SimulationRunOut)
def get_simulation_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationRunOut:
    rec = SimulationService.get_owned_run(db, run_id, current_user)
    return SimulationRunOut.model_validate(rec)


@router.post("/runs/{run_id}/cancel", response_model=SimulationRunOut)
def cancel_simulation_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationRunOut:
    return SimulationService.cancel_run(db, current_user, run_id)


@router.delete("/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_simulation_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    SimulationService.delete_run(db, current_user, run_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/runs/compare", response_model=SimulationCompareResponse)
async def compare_simulation_runs(
    payload: SimulationCompareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationCompareResponse:
    return await SimulationService.compare_runs(db, current_user, payload)


@router.post("/runs/{run_id}/export")
def export_simulation_artifact(
    run_id: str,
    payload: SimulationExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data, media, filename, saved_file = SimulationService.export_artifact(
        db=db,
        user=current_user,
        run_id=run_id,
        fmt=payload.format,
        save_to_project=payload.save_to_project,
    )
    if saved_file is not None:
        return saved_file
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/ai/recommend")
async def ai_recommend_simulation(
    payload: SimulationAiRecommendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return await SimulationService.ai_recommend(db, current_user, payload)


@router.post("/ai/explain")
async def ai_explain_simulation(
    payload: SimulationAiExplainRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return await SimulationService.ai_explain(db, current_user, payload)
