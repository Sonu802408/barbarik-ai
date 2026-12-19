import collections
import logging
import sys
import threading
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List

from pythonjsonlogger.json import JsonFormatter

_ERROR_LOCK = threading.Lock()
_ERROR_RING: Deque[Dict[str, Any]] = collections.deque(maxlen=100)


def record_system_error(
    source: str,
    code: str,
    message: str,
    status_code: int = 500,
    path: str = "",
) -> None:
    """Record sanitized error telemetry in an in-memory bounded ring buffer."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source[:80],
        "code": code[:80],
        "status_code": int(status_code),
        "path": path[:200],
        "message": str(message)[:400],
    }
    with _ERROR_LOCK:
        _ERROR_RING.appendleft(entry)


def get_recent_system_errors(limit: int = 50) -> List[Dict[str, Any]]:
    with _ERROR_LOCK:
        return list(_ERROR_RING)[: max(1, min(limit, 100))]


def configure_logging(debug: bool = False) -> None:
    """Configure structured logging for backend services."""
    level = logging.DEBUG if debug else logging.INFO
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Clear existing handlers to avoid duplicate logs under reload
    root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    formatter = JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s",
        rename_fields={"asctime": "timestamp", "levelname": "level", "name": "logger"},
    )
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)

    # Quiet noisy third-party loggers in info mode
    if not debug:
        logging.getLogger("uvicorn.access").setLevel(logging.INFO)
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
