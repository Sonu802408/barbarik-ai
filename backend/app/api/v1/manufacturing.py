from typing import List, Optional

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.manufacturing import (
    ManufacturingExportRequest,
    ManufacturingPlanCreate,
    ManufacturingPlanListResponse,
    ManufacturingPlanOut,
    ManufacturingPlanUpdate,
    Print3DSliceRequest,
    SupplierItemCreate,
    SupplierItemOut,
    SupplierItemUpdate,
)
from app.services.manufacturing_service import ManufacturingService

router = APIRouter(prefix="/manufacturing", tags=["Manufacturing, BOM & Costing Studio"])


@router.get("/capabilities")
def get_manufacturing_capabilities(current_user: User = Depends(get_current_user)) -> dict:
    return ManufacturingService.get_capabilities()


@router.get("/suppliers", response_model=List[SupplierItemOut])
def list_suppliers(
    search: Optional[str] = None,
    category: Optional[str] = None,
    verified_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[SupplierItemOut]:
    return ManufacturingService.list_suppliers(db, current_user, search=search, category=category, verified_only=verified_only)


@router.post("/suppliers", response_model=SupplierItemOut, status_code=status.HTTP_201_CREATED)
def create_supplier_item(
    payload: SupplierItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SupplierItemOut:
    return ManufacturingService.create_or_verify_supplier_item(db, current_user, payload)


@router.patch("/suppliers/{item_id}", response_model=SupplierItemOut)
def update_supplier_item(
    item_id: str,
    payload: SupplierItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SupplierItemOut:
    return ManufacturingService.update_supplier_item(db, current_user, item_id, payload)


@router.delete("/suppliers/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supplier_item(
    item_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    ManufacturingService.delete_supplier_item(db, current_user, item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/plans", response_model=ManufacturingPlanListResponse)
def list_manufacturing_plans(
    project_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ManufacturingPlanListResponse:
    return ManufacturingService.list_plans(db, current_user, project_id=project_id)


@router.post("/plans", response_model=ManufacturingPlanOut, status_code=status.HTTP_201_CREATED)
def create_manufacturing_plan(
    payload: ManufacturingPlanCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ManufacturingPlanOut:
    return ManufacturingService.create_plan(db, current_user, payload)


@router.get("/plans/{plan_id}", response_model=ManufacturingPlanOut)
def get_manufacturing_plan(
    plan_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ManufacturingPlanOut:
    return ManufacturingPlanOut.model_validate(ManufacturingService.get_owned_plan(db, plan_id, current_user))


@router.patch("/plans/{plan_id}", response_model=ManufacturingPlanOut)
def update_manufacturing_plan(
    plan_id: str,
    payload: ManufacturingPlanUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ManufacturingPlanOut:
    return ManufacturingService.update_plan(db, current_user, plan_id, payload)


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_manufacturing_plan(
    plan_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    ManufacturingService.delete_plan(db, current_user, plan_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/plans/{plan_id}/print-3d", response_model=ManufacturingPlanOut)
def plan_3d_print_slice(
    plan_id: str,
    payload: Print3DSliceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ManufacturingPlanOut:
    return ManufacturingService.run_3d_print_slice(db, current_user, plan_id, payload)


@router.post("/plans/{plan_id}/sync-suppliers", response_model=ManufacturingPlanOut)
def sync_plan_with_suppliers(
    plan_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ManufacturingPlanOut:
    return ManufacturingService.sync_plan_with_suppliers(db, current_user, plan_id)


@router.post("/plans/{plan_id}/export")
def export_manufacturing_package(
    plan_id: str,
    payload: ManufacturingExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data, media, filename, saved_file = ManufacturingService.export_package(
        db=db,
        user=current_user,
        plan_id=plan_id,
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
