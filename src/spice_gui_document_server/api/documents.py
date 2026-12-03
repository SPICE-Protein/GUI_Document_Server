"""Document metadata, listing and upload."""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from sqlalchemy import func, select

from ..models import Document, DocumentLock, DocumentVersion
from ..models.base import utcnow
from ..schemas.document import DocumentPatch
from ..services.documents import (
    document_payloads,
    ensure_folder,
    get_document,
    guessed_mime,
    store_upload,
)
from ..services.events import audit, emit
from ..services.lookups import active_lock_for
from ..services.permissions import require_library, require_role
from ..services.security import clean_filename, kind_for
from .deps import CurrentPrincipal, DbSession, TokenPrincipal, require_scope

router = APIRouter(prefix="/api", tags=["documents"])


async def _assert_metadata_writable(db: DbSession, document: Document, user_id: str) -> None:
    active = await active_lock_for(db, document.id)
    if active is not None and active[0].user_id != user_id:
        raise HTTPException(status_code=423, detail="document is locked by another user")


@router.get("/libraries/{library_id}/documents")
async def list_documents(
    library_id: str,
    principal: CurrentPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:read"))],
    db: DbSession,
    folder_id: str | None = Query(default=None, description="folder id, or 'root'"),
    q: str | None = Query(default=None, max_length=200),
    kind: str | None = Query(default=None, max_length=32),
    sort: str = Query(default="updated", pattern="^(updated|created|name|size)$"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict:
    await require_library(db, principal.user, library_id, "viewer")
    filters = [Document.library_id == library_id, Document.deleted_at.is_(None)]
    if folder_id == "root":
        filters.append(Document.folder_id.is_(None))
    elif folder_id:
        filters.append(Document.folder_id == folder_id)
    if q:
        filters.append(Document.name.ilike(f"%{q.strip()}%"))
    if kind:
        filters.append(Document.kind == kind)

    sort_column = {
        "updated": Document.updated_at,
        "created": Document.created_at,
        "name": Document.name,
        "size": Document.size,
    }[sort]
    sort_column = sort_column.asc() if order == "asc" else sort_column.desc()
    total = await db.scalar(select(func.count(Document.id)).where(*filters))
    documents = (await db.scalars(select(Document).where(*filters).order_by(sort_column).limit(limit).offset(offset))).all()
    return {
        "documents": await document_payloads(db, list(documents)),
        "total": total or 0,
        "limit": limit,
        "offset": offset,
    }


@router.post("/libraries/{library_id}/documents")
async def upload_document(
    library_id: str,
    request: Request,
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:write"))],
    db: DbSession,
    file: UploadFile = File(...),
    folder_id: str | None = Form(default=None),
    name: str | None = Form(default=None),
    note: str = Form(default=""),
) -> dict:
    await require_role(db, principal.user, library_id, "editor")
    folder = await ensure_folder(db, library_id, folder_id or None)
    settings = request.app.state.settings
    store = request.app.state.store
    original = file.filename or "file"
    display_name = clean_filename(name or original)
    if name and "." not in display_name:
        suffix = original.rsplit(".", 1)[1] if "." in original else ""
        if suffix:
            display_name = f"{display_name}.{suffix}"
    mime = guessed_mime(display_name, file.content_type)
    sha256, size = await store_upload(store, file, settings.max_upload_bytes)
    document = Document(
        library_id=library_id,
        folder_id=folder.id if folder else None,
        name=display_name,
        kind=kind_for(display_name, mime),
        mime=mime,
        size=size,
        sha256=sha256,
        version=1,
        note=note,
        created_by=principal.user.id,
        updated_by=principal.user.id,
    )
    db.add(document)
    await db.flush()
    db.add(
        DocumentVersion(
            document_id=document.id,
            version=1,
            sha256=sha256,
            size=size,
            mime=mime,
            note=note,
            created_by=principal.user.id,
        )
    )
    emit(
        db,
        library_id=library_id,
        type_="document.created",
        payload={"id": document.id, "name": display_name, "size": size},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="document_upload",
        resource_type="document",
        resource_id=document.id,
        detail={"name": display_name, "size": size},
        ip=principal.ip,
    )
    payload = (await document_payloads(db, [document]))[0]
    return {"document": payload}


@router.get("/documents/{document_id}")
async def get_document_metadata(
    document_id: str,
    principal: CurrentPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:read"))],
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    role = await require_role(db, principal.user, document.library_id, "viewer")
    payload = (await document_payloads(db, [document]))[0]
    return {"document": payload, "role": role}


@router.patch("/documents/{document_id}")
async def update_document(
    document_id: str,
    body: DocumentPatch,
    principal: CurrentPrincipal,
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "editor")
    await _assert_metadata_writable(db, document, principal.user.id)
    if body.name is not None:
        document.name = clean_filename(body.name)
        document.kind = kind_for(document.name, document.mime)
    if body.note is not None:
        document.note = body.note
    if "folder_id" in body.model_fields_set:
        folder = await ensure_folder(db, document.library_id, body.folder_id)
        document.folder_id = folder.id if folder else None
    document.updated_by = principal.user.id
    document.updated_at = utcnow()
    emit(db, library_id=document.library_id, type_="document.updated", payload={"id": document.id}, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="document_update",
        resource_type="document",
        resource_id=document.id,
        detail=body.model_dump(exclude_unset=True),
        ip=principal.ip,
    )
    return {"document": (await document_payloads(db, [document]))[0]}


@router.delete("/documents/{document_id}")
async def delete_document(document_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "editor")
    await _assert_metadata_writable(db, document, principal.user.id)
    now = utcnow()
    document.deleted_at = now
    await db.execute(
        DocumentLock.__table__.update()
        .where(DocumentLock.document_id == document.id, DocumentLock.released_at.is_(None))
        .values(released_at=now)
    )
    emit(
        db,
        library_id=document.library_id,
        type_="document.deleted",
        payload={"id": document.id, "name": document.name},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="document_delete",
        resource_type="document",
        resource_id=document.id,
        detail={"name": document.name},
        ip=principal.ip,
    )
    return {"ok": True}
