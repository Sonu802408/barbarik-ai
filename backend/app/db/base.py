from datetime import datetime, timezone
from typing import Any, Dict

from sqlalchemy import DateTime, JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Portable JSON column: uses PostgreSQL JSONB when connected to PostgreSQL,
# and standard JSON when running on SQLite or other SQL dialects.
JSONType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    """Base declarative class for all BARBARIK AI ORM models."""

    type_annotation_map = {
        Dict[str, Any]: JSONType,
    }


def make_utc_datetime_column():
    return DateTime(timezone=True)
