"""Import every model so SQLAlchemy registers the full metadata."""

from .base import Base
from .board import Board, BoardTask, TaskComment, TaskEvent
from .document import Document, DocumentLock, DocumentVersion, Folder
from .event import AuditEvent, Event
from .inventory import InventoryItem
from .library import Library, LibraryMember
from .server import Invite, ServerSettings
from .thread import Post, PostDocument, Thread, ThreadCategory, ThreadRead
from .user import ApiToken, Session, User

__all__ = [
    "ApiToken",
    "AuditEvent",
    "Base",
    "Board",
    "BoardTask",
    "Document",
    "DocumentLock",
    "DocumentVersion",
    "Event",
    "Folder",
    "InventoryItem",
    "Invite",
    "Library",
    "LibraryMember",
    "Post",
    "PostDocument",
    "ServerSettings",
    "Session",
    "TaskComment",
    "TaskEvent",
    "Thread",
    "ThreadCategory",
    "ThreadRead",
    "User",
]
