"""Document version history, historical downloads and restore."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select

from ..models import DocumentVersion
from ..services.documents import (
    add_version,
    content_disposition,
    document_payloads,
    etag_for,
    get_document,
    require_if_match,
)
from ..services.events import audit, emit
from ..services.locks import require_write_lock
from ..services.permissions import require_role
from ..services.serializers import version_dict
from .deps import CurrentPrincipal, DbSession, TokenPrincipal, require_scope

router = APIRouter(prefix="/api", tags=["versions"])


@router.get("/documents/{document_id}/versions")
async def list_versions(
    document_id: str,
    principal: CurrentPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:read"))],
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "viewer")
    versions = (
        await db.scalars(
            select(DocumentVersion).where(DocumentVersion.document_id == document_id).order_by(DocumentVersion.version.desc())
        )
    ).all()
    names = {version.created_by: "" for version in versions}
    if names:
        from ..services.lookups import display_names

        names = await display_names(db, set(names))
    return {"versions": [version_dict(version, names) for version in versions]}


@router.get("/documents/{document_id}/versions/{version}/content")
async def download_version(
    document_id: str,
    version: int,
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:read"))],
    db: DbSession,
    request: Request,
) -> FileResponse:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "viewer")
    row = await db.scalar(
        select(DocumentVersion).where(DocumentVersion.document_id == document_id, DocumentVersion.version == version)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="version not found")
    try:
        path = request.app.state.store.path_for(row.sha256)
    except FileNotFoundError:
        raise HTTPException(status_code=410, detail="stored content is missing") from None
    return FileResponse(
        path,
        media_type=row.mime,
        headers={
            "ETag": etag_for(row.version),
            "Content-Disposition": content_disposition(document.name),
            "Accept-Ranges": "bytes",
        },
    )


@router.post("/documents/{document_id}/versions/{version}/restore")
async def restore_version(
    document_id: str,
    version: int,
    request: Request,
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:write"))],
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "editor")
    await require_write_lock(db, document, principal.user, request.headers.get("x-sgds-lock"))
    require_if_match(request, document)
    row = await db.scalar(
        select(DocumentVersion).where(DocumentVersion.document_id == document_id, DocumentVersion.version == version)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="version not found")
    note = f"Restored from version {version}"
    created = await add_version(
        db,
        document,
        sha256=row.sha256,
        size=row.size,
        mime=row.mime,
        user=principal.user,
        note=note,
    )
    emit(
        db,
        library_id=document.library_id,
        type_="document.restored",
        payload={"id": document.id, "from": version, "version": created.version},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="document_restore",
        resource_type="document",
        resource_id=document.id,
        detail={"from": version, "version": created.version},
        ip=principal.ip,
    )
    return {
        "document": (await document_payloads(db, [document]))[0],
        "version": created.version,
        "version_detail": version_dict(created),
    }
