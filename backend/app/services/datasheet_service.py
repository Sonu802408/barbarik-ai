import re
import uuid
from typing import Any, Dict, List, Optional

import fitz  # PyMuPDF
from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.integrations.storage.local import get_storage_backend, sanitize_filename
from app.models.electronics import DatasheetDocument
from app.models.file import ProjectFile
from app.models.user import User
from app.schemas.electronics import DatasheetListResponse, DatasheetOut
from app.services.project_service import ProjectService

SPEC_PATTERNS: List[tuple[str, re.Pattern[str]]] = [
    ("Supply / Operating Voltage", re.compile(r"(?:V[CcDd]{2}|Supply Voltage|Operating Voltage|Input Voltage)[^\n]{0,40}?(\d+(?:\.\d+)?\s*(?:to|-|~)\s*\d+(?:\.\d+)?\s*V|\d+(?:\.\d+)?\s*V)", re.IGNORECASE)),
    ("Max Voltage Rating", re.compile(r"(?:Maximum|Max\.?|Absolute Max)[^\n]{0,35}?(\d+(?:\.\d+)?\s*V)", re.IGNORECASE)),
    ("Current Rating", re.compile(r"(?:Output Current|Supply Current|Max(?:imum)? Current|I[CcDdOo])[^\n]{0,35}?(\d+(?:\.\d+)?\s*(?:mA|uA|µA|A))", re.IGNORECASE)),
    ("Frequency / Clock", re.compile(r"(?:Clock|Frequency|Bandwidth)[^\n]{0,35}?(\d+(?:\.\d+)?\s*(?:MHz|kHz|GHz|Hz))", re.IGNORECASE)),
    ("Operating Temperature", re.compile(r"(?:Operating Temperature|T[Aa]|Junction Temp)[^\n]{0,35}?(-?\d+\s*°?\s*C\s*(?:to|-|~)\s*\+?\d+\s*°?\s*C)", re.IGNORECASE)),
    ("Package", re.compile(r"\b(SOT-23|SOT-223|SOIC-\d+|TSSOP-\d+|QFN-\d+|LQFP-\d+|UFQFPN-\d+|0603|0805|0402|SOD-123|DIP-\d+)\b")),
]


class DatasheetService:
    """Uploads PDF component datasheets and extracts page-attributed specifications using PyMuPDF."""

    @staticmethod
    async def upload_datasheet(
        db: Session,
        user: User,
        upload: UploadFile,
        project_id: Optional[str] = None,
        component_id: Optional[str] = None,
    ) -> DatasheetOut:
        if project_id:
            ProjectService.get_owned_project(db, project_id, user)

        settings = get_settings()
        safe_name = sanitize_filename(upload.filename or "datasheet.pdf")
        if not safe_name.lower().endswith(".pdf"):
            raise ValidationError("Only PDF datasheets (.pdf) are supported.")

        data = await upload.read()
        if not data:
            raise ValidationError("Uploaded PDF is empty.")
        if len(data) > settings.max_upload_bytes:
            raise ValidationError(f"Datasheet exceeds {settings.MAX_UPLOAD_SIZE_MB} MB limit.")

        try:
            doc = fitz.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise ValidationError(f"Invalid or corrupted PDF file: {exc}") from exc

        pages_text: List[Dict[str, Any]] = []
        extracted_specs: List[Dict[str, Any]] = []
        seen_specs: set[tuple[str, str, int]] = set()

        for idx in range(min(len(doc), 120)):
            page_num = idx + 1
            text = doc[idx].get_text("text") or ""
            pages_text.append({"page_number": page_num, "text": text[:6000]})
            for spec_name, pat in SPEC_PATTERNS:
                for m in pat.finditer(text):
                    val = m.group(1).strip()
                    key = (spec_name, val, page_num)
                    if key in seen_specs:
                        continue
                    seen_specs.add(key)
                    start = max(0, m.start() - 40)
                    end = min(len(text), m.end() + 50)
                    excerpt = " ".join(text[start:end].split())
                    extracted_specs.append(
                        {
                            "spec_name": spec_name,
                            "value": val,
                            "page_number": page_num,
                            "excerpt": excerpt,
                        }
                    )
                    if len(extracted_specs) >= 40:
                        break
        page_count = len(doc)
        doc.close()

        file_id = str(uuid.uuid4())
        storage = get_storage_backend()
        stored = storage.save(
            project_id=project_id or f"user_{user.id}",
            category="pdf",
            file_id=file_id,
            extension=".pdf",
            data=data,
        )

        project_file_id: Optional[str] = None
        if project_id:
            pf = ProjectFile(
                id=file_id,
                project_id=project_id,
                uploaded_by=user.id,
                original_filename=safe_name,
                storage_key=stored.storage_key,
                storage_backend=stored.backend,
                category="pdf",
                content_type="application/pdf",
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                metadata_json={"datasheet_page_count": page_count},
            )
            db.add(pf)
            db.flush()
            project_file_id = pf.id
            ProjectService._record_history(
                db=db,
                project_id=project_id,
                actor_id=user.id,
                event_type="datasheet_uploaded",
                module_name="electronics_circuit",
                summary=f"Uploaded datasheet '{safe_name}' ({page_count} pages, {len(extracted_specs)} extracted specs).",
                payload={"file_id": pf.id},
            )

        ds = DatasheetDocument(
            user_id=user.id,
            project_id=project_id,
            project_file_id=project_file_id,
            component_id=component_id,
            filename=safe_name,
            storage_key=stored.storage_key,
            page_count=page_count,
            extracted_specs_json=extracted_specs,
            pages_text_json=pages_text,
        )
        db.add(ds)
        db.commit()
        db.refresh(ds)
        return DatasheetOut.model_validate(ds)

    @staticmethod
    def list_datasheets(
        db: Session,
        user: User,
        project_id: Optional[str] = None,
    ) -> DatasheetListResponse:
        stmt = select(DatasheetDocument).where(DatasheetDocument.user_id == user.id)
        if project_id:
            ProjectService.get_owned_project(db, project_id, user)
            stmt = stmt.where(DatasheetDocument.project_id == project_id)
        stmt = stmt.order_by(DatasheetDocument.created_at.desc())
        rows = list(db.scalars(stmt).all())
        return DatasheetListResponse(
            items=[DatasheetOut.model_validate(r) for r in rows],
            total=len(rows),
        )

    @staticmethod
    def get_owned_datasheet(db: Session, datasheet_id: str, user: User) -> DatasheetOut:
        ds = db.scalar(select(DatasheetDocument).where(DatasheetDocument.id == datasheet_id))
        if ds is None:
            raise NotFoundError("DatasheetDocument", datasheet_id)
        if ds.user_id != user.id:
            raise ForbiddenError("You do not have access to this datasheet.")
        return DatasheetOut.model_validate(ds)
