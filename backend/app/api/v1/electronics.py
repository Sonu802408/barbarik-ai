from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.electronics import (
    CalculationRequest,
    CalculationResponse,
    CircuitCreate,
    CircuitGenerateRequest,
    CircuitListResponse,
    CircuitOut,
    CircuitUpdate,
    DatasheetListResponse,
    DatasheetOut,
    ElectronicComponentCreate,
    ElectronicComponentListResponse,
    ElectronicComponentOut,
    PowerSafetyRequest,
    WiringDiagramRequest,
)
from app.services.datasheet_service import DatasheetService
from app.services.electrical_calc_service import ElectricalCalculatorService
from app.services.electronics_library_service import ElectronicsLibraryService
from app.services.electronics_studio_service import ElectronicsStudioService

router = APIRouter(prefix="/electronics", tags=["Electronics & Circuit Studio"])


@router.get("/components", response_model=ElectronicComponentListResponse)
def list_components(
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ElectronicComponentListResponse:
    return ElectronicsLibraryService.list_components(db, category=category, search=search)


@router.post("/components", response_model=ElectronicComponentOut, status_code=status.HTTP_201_CREATED)
def create_component(
    payload: ElectronicComponentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ElectronicComponentOut:
    return ElectronicsLibraryService.create_component(db, current_user, payload)


@router.post("/calculate", response_model=CalculationResponse)
def run_electrical_calculator(
    payload: CalculationRequest,
    current_user: User = Depends(get_current_user),
) -> CalculationResponse:
    return ElectricalCalculatorService.calculate(payload)


@router.post("/power-safety")
def analyze_power_and_battery_safety(
    payload: PowerSafetyRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    return ElectricalCalculatorService.analyze_power_safety(payload)


@router.get("/circuits", response_model=CircuitListResponse)
def list_circuits(
    project_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitListResponse:
    return ElectronicsStudioService.list_circuits(db, current_user, project_id=project_id)


@router.post("/circuits", response_model=CircuitOut, status_code=status.HTTP_201_CREATED)
def create_circuit(
    payload: CircuitCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitOut:
    return ElectronicsStudioService.create_circuit(db, current_user, payload)


@router.post("/circuits/generate")
async def generate_circuit(
    payload: CircuitGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return await ElectronicsStudioService.generate_circuit_with_ai(db, current_user, payload)


@router.post("/wiring-diagram")
async def generate_wiring_diagram(
    payload: WiringDiagramRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return await ElectronicsStudioService.generate_wiring_diagram(db, current_user, payload)


@router.get("/circuits/{circuit_id}", response_model=CircuitOut)
def get_circuit(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitOut:
    return CircuitOut.model_validate(ElectronicsStudioService.get_owned_circuit(db, circuit_id, current_user))


@router.patch("/circuits/{circuit_id}", response_model=CircuitOut)
def update_circuit(
    circuit_id: str,
    payload: CircuitUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitOut:
    return ElectronicsStudioService.update_circuit(db, current_user, circuit_id, payload)


@router.delete("/circuits/{circuit_id}", response_model=MessageResponse)
def delete_circuit(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    ElectronicsStudioService.delete_circuit(db, current_user, circuit_id)
    return MessageResponse(message="Circuit design deleted successfully.")


@router.post("/circuits/{circuit_id}/erc", response_model=CircuitOut)
def run_circuit_erc(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitOut:
    return ElectronicsStudioService.run_erc(db, current_user, circuit_id)


@router.post("/datasheets/upload", response_model=DatasheetOut, status_code=status.HTTP_201_CREATED)
async def upload_datasheet(
    file: UploadFile = File(...),
    project_id: Optional[str] = Form(default=None),
    component_id: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DatasheetOut:
    return await DatasheetService.upload_datasheet(
        db=db,
        user=current_user,
        upload=file,
        project_id=project_id or None,
        component_id=component_id or None,
    )


@router.get("/datasheets", response_model=DatasheetListResponse)
def list_datasheets(
    project_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DatasheetListResponse:
    return DatasheetService.list_datasheets(db, current_user, project_id=project_id)


@router.get("/datasheets/{datasheet_id}", response_model=DatasheetOut)
def get_datasheet(
    datasheet_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DatasheetOut:
    return DatasheetService.get_owned_datasheet(db, datasheet_id, current_user)
