import base64
import mimetypes
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import jwt

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError

_BLOCKED_COMMAND_PATTERNS = [
    re.compile(r"(^|\s)(rm\s+-rf\s+/|del\s+/s\s+/q\s+[a-z]:\\|format\s+[a-z]:)", re.IGNORECASE),
    re.compile(r"(^|\s)(shutdown|reboot|reg\s+delete|mkfs|dd\s+if=)", re.IGNORECASE),
    re.compile(r"(\.\.[/\\]|^[a-zA-Z]:[/\\])"),
]

_WORKSPACE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{3,80}$")


class WorkspaceService:
    """Manages isolated per-user / per-project coding workspaces for Agent Mode."""

    @staticmethod
    def resolve_workspace_id(project_id: Optional[str], conversation_id: str) -> str:
        if project_id:
            clean_proj = re.sub(r"[^a-zA-Z0-9_-]", "_", project_id)
            return f"proj_{clean_proj}"
        clean_conv = re.sub(r"[^a-zA-Z0-9_-]", "_", conversation_id)
        return f"conv_{clean_conv}"

    @staticmethod
    def get_workspace_root(user_id: str, workspace_id: str) -> Path:
        if not _WORKSPACE_ID_RE.match(workspace_id):
            raise ValidationError("Invalid workspace identifier.")
        settings = get_settings()
        safe_user = re.sub(r"[^a-zA-Z0-9_-]", "_", user_id)
        base = Path(settings.STORAGE_LOCAL_ROOT).resolve() / "ai_workspaces" / safe_user / workspace_id
        base.mkdir(parents=True, exist_ok=True)
        return base

    @staticmethod
    def _resolve_safe_path(root: Path, rel_path: str) -> Path:
        cleaned = (rel_path or ".").strip().replace("\\", "/")
        if cleaned in ("", "."):
            return root
        if cleaned.startswith("/") or (len(cleaned) >= 2 and cleaned[1] == ":"):
            raise ValidationError(f"Absolute paths are not allowed: '{rel_path}'. Use workspace-relative paths.")
        target = (root / cleaned).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ForbiddenError(f"Path '{rel_path}' escapes the isolated workspace.") from exc
        return target

    @staticmethod
    def list_files(user_id: str, workspace_id: str, rel_path: str = ".") -> Dict[str, Any]:
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        target = WorkspaceService._resolve_safe_path(root, rel_path)
        if not target.exists():
            return {"workspace_id": workspace_id, "path": rel_path, "entries": [], "has_index_html": False}

        entries: List[Dict[str, Any]] = []
        for item in sorted(root.rglob("*")):
            if any(part in {"node_modules", ".git", "__pycache__", ".venv"} for part in item.parts):
                continue
            rel = item.relative_to(root).as_posix()
            if rel_path not in ("", ".") and not (rel == rel_path or rel.startswith(rel_path.rstrip("/") + "/")):
                continue
            entries.append(
                {
                    "path": rel,
                    "type": "dir" if item.is_dir() else "file",
                    "size_bytes": item.stat().st_size if item.is_file() else 0,
                }
            )
            if len(entries) >= 250:
                break

        has_index = (root / "index.html").is_file()
        return {
            "workspace_id": workspace_id,
            "path": rel_path,
            "entries": entries,
            "has_index_html": has_index,
        }

    @staticmethod
    def read_file(
        user_id: str,
        workspace_id: str,
        rel_path: str,
        start_line: int = 1,
        end_line: int = 250,
    ) -> Dict[str, Any]:
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        target = WorkspaceService._resolve_safe_path(root, rel_path)
        if not target.is_file():
            raise NotFoundError("Workspace file", rel_path)

        text = target.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        total_lines = len(lines)
        start = max(1, int(start_line or 1))
        end = min(total_lines, max(start, int(end_line or start + 249)))
        selected = [f"{idx}: {lines[idx - 1]}" for idx in range(start, end + 1)]
        return {
            "path": target.relative_to(root).as_posix(),
            "start_line": start,
            "end_line": end,
            "total_lines": total_lines,
            "content": "\n".join(selected),
            "raw_content": text if total_lines <= 400 else "\n".join(lines[start - 1 : end]),
        }

    @staticmethod
    def write_file(user_id: str, workspace_id: str, rel_path: str, content: str) -> Dict[str, Any]:
        if not rel_path or rel_path.strip() in (".", "/"):
            raise ValidationError("Provide a valid relative file path (e.g., 'index.html' or 'src/app.py').")
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        target = WorkspaceService._resolve_safe_path(root, rel_path)
        if target.exists() and target.is_dir():
            raise ValidationError(f"'{rel_path}' is a directory.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        rel = target.relative_to(root).as_posix()
        return {
            "path": rel,
            "bytes_written": len(content.encode("utf-8")),
            "line_count": len(content.splitlines()),
            "is_html": rel.lower().endswith((".html", ".htm")),
        }

    @staticmethod
    def write_binary_attachment(
        user_id: str,
        workspace_id: str,
        filename: str,
        base64_data: str,
    ) -> Dict[str, Any]:
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(filename or "upload.bin").name)
        if not safe_name:
            safe_name = "upload.bin"
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        target = WorkspaceService._resolve_safe_path(root, f"uploads/{safe_name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        raw_bytes = base64.b64decode(base64_data)
        target.write_bytes(raw_bytes)
        return {
            "path": target.relative_to(root).as_posix(),
            "bytes_written": len(raw_bytes),
        }

    @staticmethod
    def edit_file(
        user_id: str,
        workspace_id: str,
        rel_path: str,
        target_text: str,
        replacement: str,
    ) -> Dict[str, Any]:
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        file_path = WorkspaceService._resolve_safe_path(root, rel_path)
        if not file_path.is_file():
            raise NotFoundError("Workspace file", rel_path)
        original = file_path.read_text(encoding="utf-8", errors="replace")
        if not target_text or target_text not in original:
            raise ValidationError(
                f"Target snippet not found in '{rel_path}'. Read the file first and match exact text."
            )
        occurrences = original.count(target_text)
        updated = original.replace(target_text, replacement)
        file_path.write_text(updated, encoding="utf-8")
        return {
            "path": file_path.relative_to(root).as_posix(),
            "replacements": occurrences,
            "bytes_written": len(updated.encode("utf-8")),
        }

    @staticmethod
    def search_files(
        user_id: str,
        workspace_id: str,
        query: str,
        rel_path: str = ".",
    ) -> Dict[str, Any]:
        if not query.strip():
            raise ValidationError("Search query cannot be empty.")
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        base = WorkspaceService._resolve_safe_path(root, rel_path)
        matches: List[Dict[str, Any]] = []
        needle = query.lower()

        candidates = [base] if base.is_file() else sorted(base.rglob("*"))
        for item in candidates:
            if not item.is_file():
                continue
            if any(part in {"node_modules", ".git", "__pycache__", ".venv"} for part in item.parts):
                continue
            if item.stat().st_size > 512_000:
                continue
            rel = item.relative_to(root).as_posix()
            try:
                for line_no, line in enumerate(item.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if needle in line.lower():
                        matches.append({"path": rel, "line": line_no, "text": line[:200]})
                        if len(matches) >= 60:
                            return {"query": query, "matches": matches, "truncated": True}
            except OSError:
                continue
        return {"query": query, "matches": matches, "truncated": False}

    @staticmethod
    def run_command(
        user_id: str,
        workspace_id: str,
        command: str,
        timeout_seconds: int = 25,
    ) -> Dict[str, Any]:
        cmd = (command or "").strip()
        if not cmd:
            raise ValidationError("Command cannot be empty.")
        if len(cmd) > 1000:
            raise ValidationError("Command exceeds 1000 characters.")
        for pattern in _BLOCKED_COMMAND_PATTERNS:
            if pattern.search(cmd):
                raise ForbiddenError("Blocked unsafe or out-of-workspace path/command pattern.")

        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        bounded_timeout = max(2, min(int(timeout_seconds or 25), 45))
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"

        try:
            completed = subprocess.run(
                cmd,
                shell=True,
                cwd=str(root),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=bounded_timeout,
                env=env,
            )
            return {
                "command": cmd,
                "exit_code": completed.returncode,
                "stdout": completed.stdout[-6000:],
                "stderr": completed.stderr[-4000:],
                "timed_out": False,
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "command": cmd,
                "exit_code": -1,
                "stdout": (exc.stdout or "")[-4000:] if isinstance(exc.stdout, str) else "",
                "stderr": f"Command timed out after {bounded_timeout}s.",
                "timed_out": True,
            }

    @staticmethod
    def create_preview_token(user_id: str, workspace_id: str) -> str:
        settings = get_settings()
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user_id,
            "wid": workspace_id,
            "purpose": "workspace_preview",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=12)).timestamp()),
        }
        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

    @staticmethod
    def verify_preview_token(token: str, workspace_id: str) -> str:
        settings = get_settings()
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        except jwt.PyJWTError as exc:
            raise ForbiddenError("Invalid or expired workspace preview token.") from exc
        if payload.get("purpose") != "workspace_preview" or payload.get("wid") != workspace_id:
            raise ForbiddenError("Preview token does not match requested workspace.")
        sub = str(payload.get("sub") or "")
        if not sub:
            raise ForbiddenError("Invalid preview token subject.")
        return sub

    @staticmethod
    def read_preview_file(user_id: str, workspace_id: str, file_path: str) -> Tuple[bytes, str]:
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        rel = (file_path or "index.html").strip().lstrip("/") or "index.html"
        target = WorkspaceService._resolve_safe_path(root, rel)
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            raise NotFoundError("Workspace preview file", rel)
        mime_type, _ = mimetypes.guess_type(str(target))
        if not mime_type:
            mime_type = "application/octet-stream"
        return target.read_bytes(), mime_type
