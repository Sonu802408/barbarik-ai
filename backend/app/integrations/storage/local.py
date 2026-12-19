import hashlib
import re
from pathlib import Path

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationError
from app.integrations.storage.base import StorageBackend, StoredObject

_SAFE_SEGMENT_RE = re.compile(r"[^a-zA-Z0-9._-]")


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name.strip()
    cleaned = _SAFE_SEGMENT_RE.sub("_", base)
    return cleaned or "artifact.bin"


class LocalStorageBackend(StorageBackend):
    """Safe local filesystem storage backend with path traversal protection."""

    backend_name = "local"

    def __init__(self, root_dir: str | Path | None = None) -> None:
        settings = get_settings()
        self.root = Path(root_dir or settings.STORAGE_LOCAL_ROOT).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, storage_key: str) -> Path:
        candidate = (self.root / storage_key).resolve()
        if self.root not in candidate.parents and candidate != self.root:
            raise ValidationError("Invalid storage key path.")
        return candidate

    def save(self, project_id: str, category: str, file_id: str, extension: str, data: bytes) -> StoredObject:
        safe_project = _SAFE_SEGMENT_RE.sub("_", project_id)
        safe_category = _SAFE_SEGMENT_RE.sub("_", category)
        safe_ext = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
        safe_ext = _SAFE_SEGMENT_RE.sub("", safe_ext)

        storage_key = f"projects/{safe_project}/{safe_category}/{file_id}{safe_ext}"
        target_path = self._resolve_key(storage_key)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(data)

        digest = hashlib.sha256(data).hexdigest()
        return StoredObject(
            storage_key=storage_key,
            backend=self.backend_name,
            size_bytes=len(data),
            sha256=digest,
        )

    def read(self, storage_key: str) -> bytes:
        target_path = self._resolve_key(storage_key)
        if not target_path.is_file():
            raise NotFoundError("StoredFile", storage_key)
        return target_path.read_bytes()

    def delete(self, storage_key: str) -> None:
        target_path = self._resolve_key(storage_key)
        if target_path.is_file():
            target_path.unlink()

    def exists(self, storage_key: str) -> bool:
        target_path = self._resolve_key(storage_key)
        return target_path.is_file()


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    backend = settings.STORAGE_BACKEND.strip().lower()
    if backend == "local":
        return LocalStorageBackend(settings.STORAGE_LOCAL_ROOT)
    raise ValidationError(f"Unsupported storage backend '{settings.STORAGE_BACKEND}'.")
