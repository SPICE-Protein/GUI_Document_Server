"""Exclusive edit leases: acquire, heartbeat, inspect and release."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from ..models import DocumentLock
from ..schemas.document import LockAcquire
from ..services.documents import get_document
from ..services.events import audit, emit
from ..services.locks import (
    acquire,
    active_lock,
    heartbeat,
    release,
)
from ..services.lookups import active_locks
from ..services.permissions import require_role
from ..services.serializers import lock_dict
from .deps import CurrentPrincipal, DbSession, TokenPrincipal, require_scope

router = APIRouter(prefix="/api", tags=["locks"])


@router.get("/documents/{document_id}/lock")
async def get_lock(
    document_id: str,
    principal: CurrentPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:read"))],
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "viewer")
    found = await active_locks(db, [document_id])
    if document_id not in found:
        return {"lock": None}
    lock, holder = found[document_id]
    return {"lock": lock_dict(lock, holder)}


@router.get("/locks")
async def list_my_locks(
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:read"))],
    db: DbSession,
) -> dict:
    rows = (
        await db.scalars(
            select(DocumentLock).where(
                DocumentLock.user_id == principal.user.id,
                DocumentLock.released_at.is_(None),
            )
        )
    ).all()
    from ..services.serializers import iso

    return {
        "locks": [
            {
                "id": lock.id,
                "document_id": lock.document_id,
                "heartbeat_at": iso(lock.heartbeat_at),
                "expires_at": iso(lock.expires_at),
            }
            for lock in rows
        ]
    }


@router.post("/documents/{document_id}/lock")
async def acquire_lock(
    document_id: str,
    body: LockAcquire,
    request: Request,
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:write"))],
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "editor")
    settings = request.app.state.settings
    ttl = body.ttl_seconds or settings.default_lock_ttl
    if ttl > settings.max_lock_ttl:
        raise HTTPException(status_code=400, detail="ttl_seconds exceeds the server maximum")
    lock, secret = await acquire(db, document, principal.user, ttl_seconds=ttl, token_id=principal.token_id)
    emit(
        db,
        library_id=document.library_id,
        type_="document.locked",
        payload={"id": document.id, "user_id": principal.user.id},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="lock_acquire",
        resource_type="document",
        resource_id=document.id,
        detail={"lock_id": lock.id, "ttl": ttl},
        ip=principal.ip,
    )
    return {
        "lock": lock_dict(lock, principal.user),
        "secret": secret,
        "lock_header": f"{lock.id}:{secret}",
    }


@router.post("/documents/{document_id}/lock/heartbeat")
async def heartbeat_lock(
    document_id: str,
    request: Request,
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:write"))],
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "editor")
    header = request.headers.get("x-sgds-lock")
    if not header or ":" not in header:
        raise HTTPException(status_code=428, detail="missing X-SGDS-Lock header")
    lock_id, secret = header.split(":", 1)
    lock = await db.get(DocumentLock, lock_id)
    if lock is None or lock.document_id != document.id:
        raise HTTPException(status_code=404, detail="lock not found")
    settings = request.app.state.settings
    lock = await heartbeat(db, lock, principal.user, secret, settings.default_lock_ttl)
    return {"lock": lock_dict(lock, principal.user)}


@router.delete("/documents/{document_id}/lock")
async def release_lock(
    document_id: str,
    request: Request,
    principal: TokenPrincipal,
    _scope: Annotated[object, Depends(require_scope("documents:write"))],
    db: DbSession,
) -> dict:
    document = await get_document(db, document_id)
    await require_role(db, principal.user, document.library_id, "editor")
    lock = await active_lock(db, document_id)
    if lock is None:
        return {"ok": True, "released": False}
    header = request.headers.get("x-sgds-lock")
    secret = header.split(":", 1)[1] if header and ":" in header else None
    force = request.query_params.get("force") == "true"
    if force and principal.user.role != "admin":
        raise HTTPException(status_code=403, detail="only an administrator can force-release a lock")
    await release(db, lock, principal.user, secret, force=force)
    emit(
        db,
        library_id=document.library_id,
        type_="document.lock_released",
        payload={"id": document.id, "forced": force},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="lock_release",
        resource_type="document",
        resource_id=document.id,
        detail={"lock_id": lock.id, "forced": force},
        ip=principal.ip,
    )
    return {"ok": True, "released": True}
