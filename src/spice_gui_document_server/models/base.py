"""Shared model helpers: ids, UTC timestamps and the declarative base."""

from datetime import UTC, datetime
from uuid import uuid4

from ..database import Base

__all__ = ["Base", "new_id", "utcnow"]


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid4().hex}"


def utcnow() -> datetime:
    """Naive UTC, because SQLite drops timezone information on round-trip."""
    return datetime.now(UTC).replace(tzinfo=None)
