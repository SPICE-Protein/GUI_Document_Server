"""Folder tree and folder lifecycle inside a library."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select, update

from ..models import Document, DocumentLock, Folder
from ..models.base import utcnow
from ..schemas.document import FolderCreate, FolderUpdate
from ..services.events import audit, emit
from ..services.lookups import active_locks, display_names
from ..services.permissions import require_library, require_role
from ..services.serializers import document_dict, folder_dict
from .deps import CurrentPrincipal, DbSession

router = APIRouter(prefix="/api", tags=["folders"])


async def _folder_or_404(db: DbSession, folder_id: str) -> Folder:
    folder = await db.get(Folder, folder_id)
    if folder is None or folder.deleted_at is not None:
        raise HTTPException(status_code=404, detail="folder not found")
    return folder


async def _parent_ok(db: DbSession, library_id: str, parent_id: str | None) -> None:
    if parent_id is None:
        return
    parent = await db.get(Folder, parent_id)
    if parent is None or parent.deleted_at is not None or parent.library_id != library_id:
        raise HTTPException(status_code=400, detail="parent folder is not in this library")


@router.get("/libraries/{library_id}/folders")
async def list_folders(library_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_library(db, principal.user, library_id, "viewer")
    folders = (
        await db.scalars(select(Folder).where(Folder.library_id == library_id, Folder.deleted_at.is_(None)).order_by(Folder.name))
    ).all()
    doc_counts = dict(
        (
            await db.execute(
                select(Document.folder_id, func.count(Document.id))
                .where(Document.library_id == library_id, Document.deleted_at.is_(None))
                .group_by(Document.folder_id)
            )
        ).all()
    )
    child_counts: dict[str | None, int] = {}
    for folder in folders:
        child_counts[folder.parent_id] = child_counts.get(folder.parent_id, 0) + 1
    return {
        "folders": [
            {
                **folder_dict(folder),
                "document_count": doc_counts.get(folder.id, 0),
                "child_count": child_counts.get(folder.id, 0),
            }
            for folder in folders
        ]
    }


@router.post("/libraries/{library_id}/folders")
async def create_folder(library_id: str, body: FolderCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "editor")
    await _parent_ok(db, library_id, body.parent_id)
    folder = Folder(
        library_id=library_id,
        parent_id=body.parent_id,
        name=body.name.strip(),
        created_by=principal.user.id,
    )
    db.add(folder)
    await db.flush()
    emit(
        db,
        library_id=library_id,
        type_="folder.created",
        payload={"id": folder.id, "parent_id": folder.parent_id},
        actor=principal.user,
    )
    audit(db, actor=principal.user, action="folder_create", resource_type="folder", resource_id=folder.id, ip=principal.ip)
    return {"folder": folder_dict(folder)}


@router.get("/folders/{folder_id}")
async def get_folder(folder_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    folder = await _folder_or_404(db, folder_id)
    role = await require_role(db, principal.user, folder.library_id, "viewer")
    return {"folder": folder_dict(folder), "role": role}


@router.patch("/folders/{folder_id}")
async def update_folder(folder_id: str, body: FolderUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    folder = await _folder_or_404(db, folder_id)
    await require_role(db, principal.user, folder.library_id, "editor")
    if body.name is not None:
        folder.name = body.name.strip()
    if "parent_id" in body.model_fields_set and body.parent_id != folder.parent_id:
        await _parent_ok(db, folder.library_id, body.parent_id)
        # Walk up from the new parent; the folder cannot become its own ancestor.
        cursor = body.parent_id
        seen: set[str] = set()
        while cursor is not None and cursor not in seen:
            if cursor == folder.id:
                raise HTTPException(status_code=400, detail="a folder cannot be moved inside itself")
            seen.add(cursor)
            parent = await db.get(Folder, cursor)
            cursor = parent.parent_id if parent else None
        folder.parent_id = body.parent_id
    emit(db, library_id=folder.library_id, type_="folder.updated", payload={"id": folder.id}, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="folder_update",
        resource_type="folder",
        resource_id=folder.id,
        detail=body.model_dump(exclude_unset=True),
        ip=principal.ip,
    )
    return {"folder": folder_dict(folder)}


@router.delete("/folders/{folder_id}")
async def delete_folder(
    folder_id: str,
    principal: CurrentPrincipal,
    db: DbSession,
    recursive: bool = Query(default=False),
) -> dict:
    folder = await _folder_or_404(db, folder_id)
    await require_role(db, principal.user, folder.library_id, "editor")

    descendants = [folder.id]
    frontier = [folder.id]
    while frontier:
        children = (await db.scalars(select(Folder.id).where(Folder.parent_id.in_(frontier), Folder.deleted_at.is_(None)))).all()
        descendants.extend(children)
        frontier = list(children)

    if not recursive:
        child_folders = await db.scalar(
            select(func.count(Folder.id)).where(Folder.parent_id == folder.id, Folder.deleted_at.is_(None))
        )
        child_documents = await db.scalar(
            select(func.count(Document.id)).where(Document.folder_id == folder.id, Document.deleted_at.is_(None))
        )
        if (child_folders or 0) + (child_documents or 0) > 0:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "folder is not empty",
                    "folders": child_folders or 0,
                    "documents": child_documents or 0,
                },
            )

    now = utcnow()
    await db.execute(update(Folder).where(Folder.id.in_(descendants), Folder.deleted_at.is_(None)).values(deleted_at=now))
    await db.execute(
        update(Document).where(Document.folder_id.in_(descendants), Document.deleted_at.is_(None)).values(deleted_at=now)
    )
    await db.execute(
        update(DocumentLock)
        .where(
            DocumentLock.document_id.in_(select(Document.id).where(Document.folder_id.in_(descendants))),
            DocumentLock.released_at.is_(None),
        )
        .values(released_at=now)
    )
    emit(
        db,
        library_id=folder.library_id,
        type_="folder.deleted",
        payload={"id": folder.id, "recursive": recursive, "folders": len(descendants)},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="folder_delete",
        resource_type="folder",
        resource_id=folder.id,
        detail={"recursive": recursive},
        ip=principal.ip,
    )
    return {"ok": True, "deleted_folders": len(descendants)}


@router.get("/libraries/{library_id}/tree")
async def library_tree(library_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_library(db, principal.user, library_id, "viewer")
    folders = (
        await db.scalars(select(Folder).where(Folder.library_id == library_id, Folder.deleted_at.is_(None)).order_by(Folder.name))
    ).all()
    documents = (
        await db.scalars(
            select(Document).where(Document.library_id == library_id, Document.deleted_at.is_(None)).order_by(Document.name)
        )
    ).all()
    names = await display_names(db, {doc.created_by for doc in documents} | {doc.updated_by for doc in documents})
    locks = await active_locks(db, [doc.id for doc in documents])

    nodes: dict[str, dict] = {folder.id: {**folder_dict(folder), "children": [], "documents": []} for folder in folders}
    root_documents: list[dict] = []
    for doc in documents:
        lock, holder = locks.get(doc.id, (None, None))
        payload = document_dict(doc, lock=lock, lock_holder=holder, names=names)
        if doc.folder_id and doc.folder_id in nodes:
            nodes[doc.folder_id]["documents"].append(payload)
        else:
            root_documents.append(payload)
    roots: list[dict] = []
    for folder in folders:
        node = nodes[folder.id]
        if folder.parent_id and folder.parent_id in nodes:
            nodes[folder.parent_id]["children"].append(node)
        else:
            roots.append(node)
    return {"library_id": library_id, "folders": roots, "documents": root_documents}
