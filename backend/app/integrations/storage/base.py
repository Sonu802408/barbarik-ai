from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, Set


class FileCategory(str, Enum):
    CAD = "cad"
    PCB = "pcb"
    MODEL_3D = "model_3d"
    IMAGE = "image"
    CODE = "code"
    PDF = "pdf"
    DOCUMENT = "document"


EXTENSION_CATEGORY_MAP: Dict[str, FileCategory] = {
    # CAD
    ".step": FileCategory.CAD,
    ".stp": FileCategory.CAD,
    ".iges": FileCategory.CAD,
    ".igs": FileCategory.CAD,
    ".fcstd": FileCategory.CAD,
    ".dxf": FileCategory.CAD,
    ".dwg": FileCategory.CAD,
    ".scad": FileCategory.CAD,
    ".fcmacro": FileCategory.CAD,
    # PCB
    ".kicad_pcb": FileCategory.PCB,
    ".kicad_sch": FileCategory.PCB,
    ".gbr": FileCategory.PCB,
    ".ger": FileCategory.PCB,
    ".drl": FileCategory.PCB,
    ".brd": FileCategory.PCB,
    ".sch": FileCategory.PCB,
    # 3D Models
    ".stl": FileCategory.MODEL_3D,
    ".obj": FileCategory.MODEL_3D,
    ".glb": FileCategory.MODEL_3D,
    ".gltf": FileCategory.MODEL_3D,
    ".3mf": FileCategory.MODEL_3D,
    # Images
    ".png": FileCategory.IMAGE,
    ".jpg": FileCategory.IMAGE,
    ".jpeg": FileCategory.IMAGE,
    ".webp": FileCategory.IMAGE,
    ".svg": FileCategory.IMAGE,
    # Code & Configuration
    ".c": FileCategory.CODE,
    ".cpp": FileCategory.CODE,
    ".h": FileCategory.CODE,
    ".hpp": FileCategory.CODE,
    ".py": FileCategory.CODE,
    ".ino": FileCategory.CODE,
    ".rs": FileCategory.CODE,
    ".ts": FileCategory.CODE,
    ".js": FileCategory.CODE,
    ".json": FileCategory.CODE,
    ".yaml": FileCategory.CODE,
    ".yml": FileCategory.CODE,
    ".toml": FileCategory.CODE,
    ".cir": FileCategory.CODE,
    ".spice": FileCategory.CODE,
    ".urdf": FileCategory.CODE,
    ".sdf": FileCategory.CODE,
    ".inp": FileCategory.CODE,
    ".xml": FileCategory.CODE,
    ".ini": FileCategory.CODE,
    ".cmake": FileCategory.CODE,
    ".tsx": FileCategory.CODE,
    ".bin": FileCategory.CODE,
    ".hex": FileCategory.CODE,
    ".uf2": FileCategory.CODE,
    # PDF & Docs
    ".pdf": FileCategory.PDF,
    ".md": FileCategory.DOCUMENT,
    ".txt": FileCategory.DOCUMENT,
    ".csv": FileCategory.DOCUMENT,
}

ALLOWED_EXTENSIONS: Set[str] = set(EXTENSION_CATEGORY_MAP.keys())


def classify_extension(filename: str) -> FileCategory | None:
    ext = Path(filename).suffix.lower()
    return EXTENSION_CATEGORY_MAP.get(ext)


@dataclass(frozen=True)
class StoredObject:
    storage_key: str
    backend: str
    size_bytes: int
    sha256: str


class StorageBackend(ABC):
    """Abstract file storage contract supporting local disk now and object stores (S3/MinIO) later."""

    backend_name: str = "base"

    @abstractmethod
    def save(self, project_id: str, category: str, file_id: str, extension: str, data: bytes) -> StoredObject:
        """Persist bytes safely and return storage metadata."""

    @abstractmethod
    def read(self, storage_key: str) -> bytes:
        """Read stored bytes by storage key."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete stored object if present."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Check whether a storage key exists."""
