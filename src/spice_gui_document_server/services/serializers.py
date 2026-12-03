"""Small dict builders shared by routers. Timestamps are UTC with a `Z`."""

from datetime import date, datetime
from typing import Any

from ..models import (
    Board,
    BoardTask,
    Document,
    DocumentLock,
    DocumentVersion,
    Folder,
    InventoryItem,
    Library,
    Post,
    TaskComment,
    Thread,
    User,
)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.replace(microsecond=0).isoformat() + "Z"


def date_iso(value: date | None) -> str | None:
    return value.isoformat() if value else None


def user_brief(user: User | None) -> dict | None:
    if user is None:
        return None
    return {"id": user.id, "username": user.username, "display_name": user.display_name or user.username}


def user_dict(user: User) -> dict:
    return {
        **user_brief(user),
        "role": user.role,
        "disabled": user.disabled,
        "orcid": user.orcid,
        "created_at": iso(user.created_at),
        "last_login_at": iso(user.last_login_at),
    }


def library_dict(library: Library, role: str, member_count: int | None = None) -> dict:
    data = {
        "id": library.id,
        "name": library.name,
        "description": library.description,
        "role": role,
        "created_by": library.created_by,
        "created_at": iso(library.created_at),
        "updated_at": iso(library.updated_at),
    }
    if member_count is not None:
        data["member_count"] = member_count
    return data


def folder_dict(folder: Folder) -> dict:
    return {
        "id": folder.id,
        "library_id": folder.library_id,
        "parent_id": folder.parent_id,
        "name": folder.name,
        "created_by": folder.created_by,
        "created_at": iso(folder.created_at),
        "updated_at": iso(folder.updated_at),
    }


def lock_dict(lock: DocumentLock, holder: User | None = None) -> dict:
    return {
        "id": lock.id,
        "document_id": lock.document_id,
        "user": user_brief(holder),
        "created_at": iso(lock.created_at),
        "heartbeat_at": iso(lock.heartbeat_at),
        "expires_at": iso(lock.expires_at),
    }


def document_dict(
    doc: Document,
    *,
    lock: DocumentLock | None = None,
    lock_holder: User | None = None,
    names: dict[str, str] | None = None,
) -> dict:
    names = names or {}
    return {
        "id": doc.id,
        "library_id": doc.library_id,
        "folder_id": doc.folder_id,
        "name": doc.name,
        "kind": doc.kind,
        "mime": doc.mime,
        "size": doc.size,
        "sha256": doc.sha256,
        "version": doc.version,
        "note": doc.note,
        "created_by": doc.created_by,
        "created_by_name": names.get(doc.created_by, ""),
        "updated_by": doc.updated_by,
        "updated_by_name": names.get(doc.updated_by, ""),
        "created_at": iso(doc.created_at),
        "updated_at": iso(doc.updated_at),
        "deleted_at": iso(doc.deleted_at),
        "lock": lock_dict(lock, lock_holder) if lock else None,
    }


def version_dict(version: DocumentVersion, names: dict[str, str] | None = None) -> dict:
    names = names or {}
    return {
        "id": version.id,
        "version": version.version,
        "sha256": version.sha256,
        "size": version.size,
        "mime": version.mime,
        "note": version.note,
        "created_by": version.created_by,
        "created_by_name": names.get(version.created_by, ""),
        "created_at": iso(version.created_at),
    }


def thread_dict(
    thread: Thread,
    *,
    names: dict[str, str] | None = None,
    category_name: str = "",
    unread: int = 0,
    last_post_author: str = "",
) -> dict:
    names = names or {}
    return {
        "id": thread.id,
        "library_id": thread.library_id,
        "category_id": thread.category_id,
        "category_name": category_name,
        "title": thread.title,
        "author": {"id": thread.author_id, "display_name": names.get(thread.author_id, "")},
        "pinned": thread.pinned,
        "locked": thread.locked,
        "solved": thread.solved,
        "post_count": thread.post_count,
        "unread": unread,
        "last_post_author": last_post_author,
        "created_at": iso(thread.created_at),
        "updated_at": iso(thread.updated_at),
        "last_post_at": iso(thread.last_post_at),
    }


def post_dict(post: Post, *, names: dict[str, str] | None = None, attachments: list[dict] | None = None) -> dict:
    names = names or {}
    return {
        "id": post.id,
        "thread_id": post.thread_id,
        "parent_id": post.parent_id,
        "author": {"id": post.author_id, "display_name": names.get(post.author_id, "")},
        "body_md": post.body_md if post.deleted_at is None else "",
        "deleted": post.deleted_at is not None,
        "created_at": iso(post.created_at),
        "edited_at": iso(post.edited_at),
        "attachments": attachments or [],
    }


def board_dict(board: Board, *, task_count: int = 0, names: dict[str, str] | None = None) -> dict:
    names = names or {}
    return {
        "id": board.id,
        "library_id": board.library_id,
        "name": board.name,
        "columns": board.columns,
        "swimlane": board.swimlane,
        "task_count": task_count,
        "created_by": board.created_by,
        "created_by_name": names.get(board.created_by, ""),
        "created_at": iso(board.created_at),
        "updated_at": iso(board.updated_at),
    }


def task_dict(
    task: BoardTask,
    *,
    names: dict[str, str] | None = None,
    comment_count: int = 0,
) -> dict:
    names = names or {}
    return {
        "id": task.id,
        "board_id": task.board_id,
        "column_id": task.column_id,
        "position": task.position,
        "title": task.title,
        "description": task.description,
        "priority": task.priority,
        "labels": task.labels or [],
        "assignee": ({"id": task.assignee_id, "display_name": names.get(task.assignee_id, "")} if task.assignee_id else None),
        "start_date": date_iso(task.start_date),
        "due_date": date_iso(task.due_date),
        "links": task.links or {},
        "checklist": task.checklist or [],
        "rev": task.rev,
        "archived": task.archived,
        "comment_count": comment_count,
        "created_by": task.created_by,
        "created_by_name": names.get(task.created_by, ""),
        "updated_by": task.updated_by,
        "updated_by_name": names.get(task.updated_by, ""),
        "created_at": iso(task.created_at),
        "updated_at": iso(task.updated_at),
        "completed_at": iso(task.completed_at),
    }


def comment_dict(comment: TaskComment, *, names: dict[str, str] | None = None) -> dict:
    names = names or {}
    return {
        "id": comment.id,
        "task_id": comment.task_id,
        "author": {"id": comment.author_id, "display_name": names.get(comment.author_id, "")},
        "body": comment.body if comment.deleted_at is None else "",
        "deleted": comment.deleted_at is not None,
        "created_at": iso(comment.created_at),
        "edited_at": iso(comment.edited_at),
    }


def event_dict(event: Any) -> dict:
    return {
        "id": event.id,
        "library_id": event.library_id,
        "type": event.type,
        "payload": event.payload,
        "actor_id": event.actor_id,
        "created_at": iso(event.created_at),
    }


def inventory_dict(item: InventoryItem) -> dict:
    return {
        "id": item.id,
        "library_id": item.library_id,
        "kind": item.kind,
        "name": item.name,
        "alias": item.alias,
        "description": item.description,
        "organism": item.organism,
        "genotype": item.genotype,
        "sequence": item.sequence,
        "concentration": item.concentration,
        "concentration_unit": item.concentration_unit,
        "quantity": item.quantity,
        "quantity_unit": item.quantity_unit,
        "location": item.location or {},
        "status": item.status,
        "qc": item.qc,
        "tags": item.tags or [],
        "parent_ids": item.parent_ids or [],
        "project_id": item.project_id,
        "doc_id": item.doc_id,
        "created_by": item.created_by,
        "updated_by": item.updated_by,
        "created_at": iso(item.created_at),
        "updated_at": iso(item.updated_at),
    }
