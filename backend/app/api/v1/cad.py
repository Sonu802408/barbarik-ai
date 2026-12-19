from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.cad_design import (
    COMPONENT_TYPES,
    CadCapabilitiesResponse,
    CadDesignCreate,
    CadDesignDuplicateRequest,
    CadDesignListResponse,
    CadDesignOut,
    CadDesignUpdate,
    CadExportRequest,
    CadGenerateRequest,
    CadVersionCreateRequest,
    CadVersionOut,
)
from app.schemas.common import MessageResponse
from app.schemas.file import ProjectFileOut
from app.services.cad_geometry_service import MATERIAL_LIBRARY
from app.services.cad_studio_service import CadStudioService
from app.services.cad_tools_service import CadToolIntegrationService

router = APIRouter(prefix="/cad", tags=["3D Design & CAD Studio"])


@router.get(
    "/capabilities",
    response_model=CadCapabilitiesResponse,
    summary="Report actual supported CAD formats, external tools, and material densities",
)
def get_cad_capabilities(current_user: User = Depends(get_current_user)) -> CadCapabilitiesResponse:
    caps = CadToolIntegrationService.detect_capabilities()
    return CadCapabilitiesResponse(
        supported_export_formats=caps["supported_export_formats"],
        external_cad_tools=caps["external_cad_tools"],
        external_3d_ai_providers=caps["external_3d_ai_providers"],
        materials=MATERIAL_LIBRARY,
        component_types=list(COMPONENT_TYPES),
        limitations_note=(
            "Mass, volume, center of mass, and clearance checks are approximate mesh calculations. "
            "STEP export requires FreeCADCmd or OpenCASCADE (cadquery/OCP) installed on the host."
        ),
    )


@router.get(
    "/designs",
    response_model=CadDesignListResponse,
    summary="List saved 3D/CAD designs",
)
def list_cad_designs(
    project_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadDesignListResponse:
    return CadStudioService.list_designs(db, current_user, project_id=project_id)


@router.post(
    "/designs",
    response_model=CadDesignOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create and save a new 3D/CAD design",
)
def create_cad_design(
    payload: CadDesignCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadDesignOut:
    return CadStudioService.create_design(db, current_user, payload)


@router.get(
    "/designs/{design_id}",
    response_model=CadDesignOut,
    summary="Load a specific 3D/CAD design",
)
def get_cad_design(
    design_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadDesignOut:
    return CadDesignOut.model_validate(CadStudioService.get_owned_design(db, design_id, current_user))


@router.patch(
    "/designs/{design_id}",
    response_model=CadDesignOut,
    summary="Update 3D/CAD scene, parameters, or create a version snapshot",
)
def update_cad_design(
    design_id: str,
    payload: CadDesignUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadDesignOut:
    return CadStudioService.update_design(db, current_user, design_id, payload)


@router.delete(
    "/designs/{design_id}",
    response_model=MessageResponse,
    summary="Delete a 3D/CAD design",
)
def delete_cad_design(
    design_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    CadStudioService.delete_design(db, current_user, design_id)
    return MessageResponse(message="CAD design deleted successfully.")


@router.post(
    "/designs/{design_id}/duplicate",
    response_model=CadDesignOut,
    status_code=status.HTTP_201_CREATED,
    summary="Duplicate a 3D/CAD design",
)
def duplicate_cad_design(
    design_id: str,
    payload: CadDesignDuplicateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadDesignOut:
    return CadStudioService.duplicate_design(db, current_user, design_id, payload)


@router.get(
    "/designs/{design_id}/versions",
    response_model=List[CadVersionOut],
    summary="List version snapshots of a 3D/CAD design",
)
def list_cad_versions(
    design_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[CadVersionOut]:
    return CadStudioService.list_versions(db, current_user, design_id)


@router.post(
    "/designs/{design_id}/versions",
    response_model=CadVersionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a named version snapshot",
)
def create_cad_version(
    design_id: str,
    payload: CadVersionCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadVersionOut:
    return CadStudioService.create_version(db, current_user, design_id, payload)


@router.post(
    "/designs/{design_id}/versions/{version_id}/restore",
    response_model=CadDesignOut,
    summary="Restore a previous CAD design version",
)
def restore_cad_version(
    design_id: str,
    version_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadDesignOut:
    return CadStudioService.restore_version(db, current_user, design_id, version_id)


@router.post(
    "/designs/{design_id}/analyze",
    response_model=CadDesignOut,
    summary="Run approximate dimensional, mass, center-of-mass & clearance analysis",
)
def analyze_cad_design(
    design_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadDesignOut:
    return CadStudioService.analyze_design(db, current_user, design_id)


@router.post(
    "/designs/{design_id}/export",
    summary="Export CAD/3D design to STL, OBJ, GLB, 3MF, SCAD, FCMacro, JSON, or STEP",
)
def export_cad_design(
    design_id: str,
    payload: CadExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.save_to_project:
        return CadStudioService.save_export_to_project(db, current_user, design_id, payload)
    design = CadStudioService.get_owned_design(db, design_id, current_user)
    data, media_type, filename = CadStudioService.export_bytes(
        design, payload.format, payload.explode_factor
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/generate",
    response_model=CadDesignOut,
    status_code=status.HTTP_201_CREATED,
    summary="Generate 3D CAD assembly (Parametric, AI-Assisted, Sketch-to-3D, Modify, or External 3D)",
)
async def generate_cad_design(
    payload: CadGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CadDesignOut:
    return await CadStudioService.generate_3d_scene(db, current_user, payload)
