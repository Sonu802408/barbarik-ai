from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.electronics import CircuitOut, PcbExportRequest, PcbLayoutUpdateRequest
from app.services.electronics_studio_service import ElectronicsStudioService
from app.services.pcb_kicad_service import PcbKiCadService

router = APIRouter(prefix="/pcb", tags=["PCB Design & KiCad Integration"])


@router.get("/capabilities")
def get_pcb_capabilities(current_user: User = Depends(get_current_user)) -> dict:
    return PcbKiCadService.get_capabilities()


@router.post("/circuits/{circuit_id}/sync-from-schematic", response_model=CircuitOut)
def sync_schematic_to_pcb(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitOut:
    return PcbKiCadService.sync_schematic_to_pcb(db, current_user, circuit_id)


@router.patch("/circuits/{circuit_id}/layout", response_model=CircuitOut)
def update_pcb_layout(
    circuit_id: str,
    payload: PcbLayoutUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitOut:
    rec = ElectronicsStudioService.get_owned_circuit(db, circuit_id, current_user)
    rec.pcb_json = payload.pcb_json
    drc = PcbKiCadService.evaluate_pcb_checks(rec)
    rec.erc_drc_json = {**(rec.erc_drc_json or {}), "pcb_drc": drc}
    db.commit()
    db.refresh(rec)
    return CircuitOut.model_validate(rec)


@router.post("/circuits/{circuit_id}/drc", response_model=CircuitOut)
def run_pcb_drc(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitOut:
    return PcbKiCadService.run_drc(db, current_user, circuit_id)


@router.post("/circuits/{circuit_id}/export")
def export_pcb_package(
    circuit_id: str,
    payload: PcbExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data, media, filename, saved_file = PcbKiCadService.export_package(
        db=db,
        user=current_user,
        circuit_id=circuit_id,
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
