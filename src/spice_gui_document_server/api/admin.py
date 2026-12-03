"""Administrator settings, invitations, statistics, audit and cleanup."""

import time
from datetime import UTC

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select

from ..models import (
    ApiToken,
    AuditEvent,
    Board,
    BoardTask,
    Document,
    DocumentLock,
    DocumentVersion,
    Folder,
    Invite,
    Library,
    Post,
    TaskComment,
    Thread,
    User,
)
from ..models import (
    Session as UserSession,
)
from ..models.base import utcnow
from ..schemas.admin import InviteCreate, ServerSettingsUpdate
from ..services.events import audit, emit
from ..services.lookups import display_names
from ..services.serializers import iso, user_brief
from ..services.server_settings import (
    get_or_create,
    invite_usable,
    new_invite_code,
    normalize_invite_code,
    profile_dict,
)
from .deps import AdminPrincipal, DbSession

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _naive_utc(value):
    if value is not None and value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def _invite_status(invite: Invite) -> str:
    if invite.revoked_at is not None:
        return "revoked"
    if invite.expires_at is not None and invite.expires_at <= utcnow():
        return "expired"
    if invite.uses >= invite.max_uses:
        return "exhausted"
    return "active"


def invite_dict(invite: Invite, creator_name: str = "", library_name: str = "") -> dict:
    return {
        "id": invite.id,
        "code": invite.code,
        "note": invite.note,
        "role": invite.role,
        "library_id": invite.library_id,
        "library_name": library_name,
        "library_role": invite.library_role,
        "max_uses": invite.max_uses,
        "uses": invite.uses,
        "status": _invite_status(invite),
        "created_by": {"id": invite.created_by, "display_name": creator_name},
        "created_at": iso(invite.created_at),
        "expires_at": iso(invite.expires_at),
        "revoked_at": iso(invite.revoked_at),
    }


@router.get("/settings")
async def get_settings(principal: AdminPrincipal, db: DbSession) -> dict:
    profile = await get_or_create(db)
    return {"settings": profile_dict(profile)}


@router.patch("/settings")
async def update_settings(body: ServerSettingsUpdate, principal: AdminPrincipal, db: DbSession) -> dict:
    profile = await get_or_create(db)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if value is None:
            continue
        if isinstance(value, str) and field in {"lab_name", "server_name"}:
            value = value.strip()
            if not value:
                raise HTTPException(status_code=400, detail=f"{field} cannot be blank")
        setattr(profile, field, value.strip() if isinstance(value, str) and field != "description" else value)
    profile.updated_by = principal.user.id
    profile.updated_at = utcnow()
    emit(db, library_id=None, type_="server.settings_updated", payload=updates, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="server_settings_update",
        resource_type="server",
        resource_id="1",
        detail=updates,
        ip=principal.ip,
    )
    return {"settings": profile_dict(profile)}


@router.get("/invites")
async def list_invites(principal: AdminPrincipal, db: DbSession) -> dict:
    invites = (await db.scalars(select(Invite).order_by(Invite.created_at.desc()))).all()
    names = await display_names(db, {invite.created_by for invite in invites})
    library_ids = {invite.library_id for invite in invites if invite.library_id}
    libraries = {}
    if library_ids:
        libraries = {
            library.id: library.name for library in (await db.scalars(select(Library).where(Library.id.in_(library_ids)))).all()
        }
    return {
        "invites": [
            invite_dict(invite, names.get(invite.created_by, ""), libraries.get(invite.library_id or "", "")) for invite in invites
        ]
    }


@router.post("/invites")
async def create_invite(body: InviteCreate, principal: AdminPrincipal, db: DbSession) -> dict:
    library: Library | None = None
    if body.library_id:
        library = await db.get(Library, body.library_id)
        if library is None:
            raise HTTPException(status_code=404, detail="library not found")
    expires_at = _naive_utc(body.expires_at)
    if expires_at is not None and expires_at <= utcnow():
        raise HTTPException(status_code=400, detail="expiry must be in the future")
    code = new_invite_code()
    for _ in range(5):
        exists = await db.scalar(select(Invite.id).where(Invite.code == normalize_invite_code(code)))
        if not exists:
            break
        code = new_invite_code()
    invite = Invite(
        code=normalize_invite_code(code),
        note=body.note.strip(),
        role=body.role,
        library_id=body.library_id,
        library_role=body.library_role,
        max_uses=body.max_uses,
        expires_at=expires_at,
        created_by=principal.user.id,
    )
    db.add(invite)
    await db.flush()
    audit(
        db,
        actor=principal.user,
        action="invite_create",
        resource_type="invite",
        resource_id=invite.id,
        detail={"role": invite.role, "max_uses": invite.max_uses, "library_id": invite.library_id},
        ip=principal.ip,
    )
    return {
        "invite": invite_dict(
            invite,
            principal.user.display_name or principal.user.username,
            library.name if library else "",
        )
    }


@router.delete("/invites/{invite_id}")
async def revoke_invite(invite_id: str, principal: AdminPrincipal, db: DbSession) -> dict:
    invite = await db.get(Invite, invite_id)
    if invite is None:
        raise HTTPException(status_code=404, detail="invite not found")
    if invite.revoked_at is None:
        invite.revoked_at = utcnow()
        audit(db, actor=principal.user, action="invite_revoke", resource_type="invite", resource_id=invite.id, ip=principal.ip)
    return {"invite": invite_dict(invite, principal.user.display_name or principal.user.username)}


@router.delete("/invites/{invite_id}/purge")
async def purge_invite(invite_id: str, principal: AdminPrincipal, db: DbSession) -> dict:
    invite = await db.get(Invite, invite_id)
    if invite is None:
        raise HTTPException(status_code=404, detail="invite not found")
    if invite.uses:
        raise HTTPException(status_code=409, detail="an invite that was used can only be revoked")
    await db.delete(invite)
    audit(db, actor=principal.user, action="invite_purge", resource_type="invite", resource_id=invite_id, ip=principal.ip)
    return {"ok": True}


@router.get("/stats")
async def stats(principal: AdminPrincipal, db: DbSession) -> dict:
    async def count(model, *conditions) -> int:
        return (await db.scalar(select(func.count()).select_from(model).where(*conditions))) or 0

    total_bytes = await db.scalar(select(func.coalesce(func.sum(DocumentVersion.size), 0)))
    kinds = (
        await db.execute(
            select(Document.kind, func.count(Document.id)).where(Document.deleted_at.is_(None)).group_by(Document.kind)
        )
    ).all()
    active_invites = 0
    for invite in (await db.scalars(select(Invite))).all():
        if invite_usable(invite):
            active_invites += 1
    return {
        "users": {
            "total": await count(User),
            "active": await count(User, User.disabled.is_(False)),
            "admins": await count(User, User.role == "admin", User.disabled.is_(False)),
        },
        "libraries": await count(Library),
        "documents": await count(Document, Document.deleted_at.is_(None)),
        "folders": await count(Folder, Folder.deleted_at.is_(None)),
        "bytes": int(total_bytes or 0),
        "threads": await count(Thread, Thread.deleted_at.is_(None)),
        "posts": await count(Post, Post.deleted_at.is_(None)),
        "boards": await count(Board),
        "tasks": await count(BoardTask, BoardTask.archived.is_(False)),
        "comments": await count(TaskComment, TaskComment.deleted_at.is_(None)),
        "locks": await count(DocumentLock, DocumentLock.released_at.is_(None), DocumentLock.expires_at > utcnow()),
        "tokens": await count(ApiToken, ApiToken.revoked_at.is_(None)),
        "invites": {"active": active_invites, "total": await count(Invite)},
        "kinds": [{"kind": kind, "count": amount} for kind, amount in kinds],
    }


@router.get("/audit")
async def audit_log(
    principal: AdminPrincipal,
    db: DbSession,
    action: str | None = Query(default=None, max_length=64),
    user_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict:
    filters = []
    if action:
        filters.append(AuditEvent.action == action)
    if user_id:
        filters.append(AuditEvent.user_id == user_id)
    total = await db.scalar(select(func.count(AuditEvent.id)).where(*filters))
    rows = (
        await db.execute(
            select(AuditEvent, User)
            .outerjoin(User, User.id == AuditEvent.user_id)
            .where(*filters)
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return {
        "events": [
            {
                "id": event.id,
                "action": event.action,
                "resource_type": event.resource_type,
                "resource_id": event.resource_id,
                "detail": event.detail,
                "ip": event.ip,
                "user": user_brief(user),
                "created_at": iso(event.created_at),
            }
            for event, user in rows
        ],
        "total": total or 0,
        "limit": limit,
        "offset": offset,
    }


@router.get("/sessions")
async def list_sessions(principal: AdminPrincipal, db: DbSession) -> dict:
    rows = (
        await db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.expires_at > utcnow())
            .order_by(UserSession.last_seen_at.desc())
        )
    ).all()
    return {
        "sessions": [
            {
                "id": user_session.id,
                "user": user_brief(user),
                "created_at": iso(user_session.created_at),
                "last_seen_at": iso(user_session.last_seen_at),
                "expires_at": iso(user_session.expires_at),
                "current": user_session.id == principal.session_id,
            }
            for user_session, user in rows
        ]
    }


@router.delete("/sessions/{session_id}")
async def revoke_session(session_id: str, principal: AdminPrincipal, db: DbSession) -> dict:
    user_session = await db.get(UserSession, session_id)
    if user_session is None:
        raise HTTPException(status_code=404, detail="session not found")
    await db.delete(user_session)
    audit(db, actor=principal.user, action="session_revoke", resource_type="session", resource_id=session_id, ip=principal.ip)
    return {"ok": True}


@router.get("/locks")
async def list_locks(principal: AdminPrincipal, db: DbSession) -> dict:
    rows = (
        await db.execute(
            select(DocumentLock, Document, User)
            .join(Document, Document.id == DocumentLock.document_id)
            .join(User, User.id == DocumentLock.user_id)
            .where(DocumentLock.released_at.is_(None), DocumentLock.expires_at > utcnow())
            .order_by(DocumentLock.expires_at)
        )
    ).all()
    return {
        "locks": [
            {
                "id": lock.id,
                "document": {"id": document.id, "name": document.name, "library_id": document.library_id},
                "user": user_brief(user),
                "created_at": iso(lock.created_at),
                "heartbeat_at": iso(lock.heartbeat_at),
                "expires_at": iso(lock.expires_at),
            }
            for lock, document, user in rows
        ]
    }


@router.delete("/locks/{lock_id}")
async def force_release_lock(lock_id: str, principal: AdminPrincipal, db: DbSession) -> dict:
    lock = await db.get(DocumentLock, lock_id)
    if lock is None:
        raise HTTPException(status_code=404, detail="lock not found")
    if lock.released_at is None:
        lock.released_at = utcnow()
        emit(
            db,
            library_id=None,
            type_="document.lock_released",
            payload={"document_id": lock.document_id, "forced": True},
            actor=principal.user,
        )
        audit(
            db,
            actor=principal.user,
            action="lock_force_release",
            resource_type="document",
            resource_id=lock.document_id,
            detail={"lock_id": lock.id},
            ip=principal.ip,
        )
    return {"ok": True}


@router.get("/tokens")
async def list_all_tokens(principal: AdminPrincipal, db: DbSession) -> dict:
    rows = (
        await db.execute(select(ApiToken, User).join(User, User.id == ApiToken.user_id).order_by(ApiToken.created_at.desc()))
    ).all()
    return {
        "tokens": [
            {
                "id": token.id,
                "name": token.name,
                "prefix": token.prefix,
                "scopes": token.scopes or [],
                "user": user_brief(user),
                "created_at": iso(token.created_at),
                "expires_at": iso(token.expires_at),
                "last_used_at": iso(token.last_used_at),
                "revoked_at": iso(token.revoked_at),
            }
            for token, user in rows
        ]
    }


@router.post("/storage/gc")
async def storage_gc(
    principal: AdminPrincipal,
    request: Request,
    db: DbSession,
    min_age_seconds: int = Query(default=3600, ge=0),
) -> dict:
    store = request.app.state.store
    referenced = set((await db.scalars(select(DocumentVersion.sha256))).all())
    referenced.update((await db.scalars(select(Document.sha256))).all())
    removed = 0
    freed = 0
    now = time.time()
    for sha256, path in list(store.iter_blobs()):
        if sha256 in referenced:
            continue
        stat = path.stat()
        if now - stat.st_mtime < min_age_seconds:
            continue
        try:
            freed += stat.st_size
            path.unlink()
            removed += 1
        except FileNotFoundError:
            continue
    audit(
        db,
        actor=principal.user,
        action="storage_gc",
        resource_type="storage",
        detail={"removed": removed, "bytes": freed},
        ip=principal.ip,
    )
    return {"removed": removed, "bytes": freed, "referenced": len(referenced)}
