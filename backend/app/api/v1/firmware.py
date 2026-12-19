from typing import List, Optional

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.firmware import (
    CompanionAppGenerateRequest,
    FirmwareAiDebugRequest,
    FirmwareAiGenerateRequest,
    FirmwareBuildRequest,
    FirmwareCommTestRequest,
    FirmwareDeviceConfigRequest,
    FirmwareExportRequest,
    FirmwareFlashRequest,
    FirmwareListResponse,
    FirmwareLocalDiagnosticsRequest,
    FirmwareOtaVerifyRequest,
    FirmwareProjectCreate,
    FirmwareProjectOut,
    FirmwareProjectUpdate,
    FirmwareReleaseCreate,
    FirmwareReleaseOut,
    TinyMLConfigureRequest,
)
from app.services.firmware_service import FirmwareService

router = APIRouter(prefix="/firmware", tags=["Firmware & Embedded Development Lab"])


@router.get("/capabilities")
def get_firmware_capabilities(current_user: User = Depends(get_current_user)) -> dict:
    return FirmwareService.get_capabilities()


@router.get("/projects", response_model=FirmwareListResponse)
def list_firmware_projects(
    project_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareListResponse:
    return FirmwareService.list_projects(db, current_user, project_id=project_id)


@router.post("/projects", response_model=FirmwareProjectOut, status_code=status.HTTP_201_CREATED)
def create_firmware_project(
    payload: FirmwareProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareProjectOut:
    return FirmwareService.create_project(db, current_user, payload)


@router.get("/projects/{fw_id}", response_model=FirmwareProjectOut)
def get_firmware_project(
    fw_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareProjectOut:
    return FirmwareProjectOut.model_validate(FirmwareService.get_owned_firmware(db, fw_id, current_user))


@router.patch("/projects/{fw_id}", response_model=FirmwareProjectOut)
def update_firmware_project(
    fw_id: str,
    payload: FirmwareProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareProjectOut:
    return FirmwareService.update_project(db, current_user, fw_id, payload)


@router.delete("/projects/{fw_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_firmware_project(
    fw_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    FirmwareService.delete_project(db, current_user, fw_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/projects/{fw_id}/build", response_model=FirmwareProjectOut)
def build_and_validate_firmware(
    fw_id: str,
    payload: FirmwareBuildRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareProjectOut:
    return FirmwareService.build_and_validate(db, current_user, fw_id, payload)


@router.post("/projects/{fw_id}/flash")
def flash_firmware_hardware(
    fw_id: str,
    payload: FirmwareFlashRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    FirmwareService.flash_device(db, current_user, fw_id, payload)
    return {"flashed": True}


@router.post("/projects/{fw_id}/communication", response_model=FirmwareProjectOut)
def configure_communication(
    fw_id: str,
    payload: FirmwareCommTestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareProjectOut:
    return FirmwareService.configure_or_test_comm(db, current_user, fw_id, payload)


@router.post("/projects/{fw_id}/companion-app", response_model=FirmwareProjectOut)
def generate_companion_app(
    fw_id: str,
    payload: CompanionAppGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareProjectOut:
    return FirmwareService.generate_companion_app(db, current_user, fw_id, payload)


@router.post("/projects/{fw_id}/tinyml", response_model=FirmwareProjectOut)
def configure_tinyml(
    fw_id: str,
    payload: TinyMLConfigureRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareProjectOut:
    return FirmwareService.configure_tinyml(db, current_user, fw_id, payload)


@router.post("/projects/{fw_id}/releases", response_model=FirmwareReleaseOut, status_code=status.HTTP_201_CREATED)
def create_firmware_release(
    fw_id: str,
    payload: FirmwareReleaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareReleaseOut:
    return FirmwareService.create_release(db, current_user, fw_id, payload)


@router.get("/projects/{fw_id}/releases", response_model=List[FirmwareReleaseOut])
def list_firmware_releases(
    fw_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[FirmwareReleaseOut]:
    return FirmwareService.list_releases(db, current_user, fw_id)


@router.post("/projects/{fw_id}/ota/verify")
def verify_ota_release(
    fw_id: str,
    payload: FirmwareOtaVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return FirmwareService.verify_ota_release(db, current_user, fw_id, payload)


@router.post("/projects/{fw_id}/ota/device-config", response_model=FirmwareProjectOut)
def update_ota_device_config(
    fw_id: str,
    payload: FirmwareDeviceConfigRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FirmwareProjectOut:
    return FirmwareService.update_ota_device_config(db, current_user, fw_id, payload)


@router.post("/projects/{fw_id}/diagnostics")
def run_local_firmware_diagnostics(
    fw_id: str,
    payload: FirmwareLocalDiagnosticsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return FirmwareService.run_local_diagnostics(db, current_user, fw_id, payload)


@router.post("/projects/{fw_id}/export")
def export_firmware_artifact(
    fw_id: str,
    payload: FirmwareExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data, media, filename, saved_file = FirmwareService.export_artifact(
        db=db,
        user=current_user,
        fw_id=fw_id,
        fmt=payload.format,
        file_path=payload.file_path,
        save_to_project=payload.save_to_project,
    )
    if saved_file is not None:
        return saved_file
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/ai/generate")
async def ai_generate_firmware(
    payload: FirmwareAiGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return await FirmwareService.ai_generate(db, current_user, payload)


@router.post("/ai/debug")
async def ai_debug_firmware(
    payload: FirmwareAiDebugRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return await FirmwareService.ai_debug(db, current_user, payload)
