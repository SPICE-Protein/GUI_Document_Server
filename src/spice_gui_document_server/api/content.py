"""Raw document bytes. Reachable only with an API token, never a web session."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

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
from .deps import DbSession, TokenPrincipal, require_scope

router = APIRouter(prefix="/api", tags=["content"])


@router.get("/documents/{document_id}/content")
async def download_content(
    document_id: str,
    request: Request,
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:read"))],
    db: DbSession,
) -> FileResponse:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "viewer")
    etag = etag_for(document.version)
    if request.headers.get("if-none-match") in {etag, f"W/{etag}"}:
        from fastapi import Response

        return Response(status_code=304, headers={"ETag": etag})
    try:
        path = request.app.state.store.path_for(document.sha256)
    except FileNotFoundError:
        raise HTTPException(status_code=410, detail="stored content is missing") from None
    return FileResponse(
        path,
        media_type=document.mime,
        headers={
            "ETag": etag,
            "Content-Disposition": content_disposition(document.name),
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-cache",
        },
    )


@router.put("/documents/{document_id}/content")
async def replace_content(
    document_id: str,
    request: Request,
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:write"))],
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "editor")
    await require_write_lock(db, document, principal.user, request.headers.get("x-sgds-lock"))
    require_if_match(request, document)

    settings = request.app.state.settings
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"file exceeds {settings.max_upload_mb} MB")
    store = request.app.state.store
    try:
        sha256, size = await store.save_async_stream(request.stream(), max_bytes=settings.max_upload_bytes)
    except ValueError as error:
        raise HTTPException(status_code=413, detail=str(error)) from None
    mime = request.headers.get("content-type") or document.mime
    note = request.headers.get("x-sgds-note")
    created = await add_version(
        db,
        document,
        sha256=sha256,
        size=size,
        mime=mime,
        user=principal.user,
        note=note,
    )
    emit(
        db,
        library_id=document.library_id,
        type_="document.content_updated",
        payload={"id": document.id, "version": created.version, "size": size},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="document_content_update",
        resource_type="document",
        resource_id=document.id,
        detail={"version": created.version, "size": size},
        ip=principal.ip,
    )
    return {"document": (await document_payloads(db, [document]))[0], "version": created.version}
