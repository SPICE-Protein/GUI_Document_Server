"""Account administration and the member directory."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from ..models import (
    ApiToken,
    BoardTask,
    Document,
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
from ..schemas.auth import ResetPassword, UserCreate, UserUpdate
from ..services.events import audit
from ..services.security import hash_password
from ..services.serializers import user_brief, user_dict
from .deps import AdminPrincipal, CurrentPrincipal, DbSession

router = APIRouter(prefix="/api/users", tags=["users"])


async def _active_admin_count(db: DbSession) -> int:
    return (await db.scalar(select(func.count(User.id)).where(User.role == "admin", User.disabled.is_(False)))) or 0


@router.get("")
async def list_users(
    principal: CurrentPrincipal,
    db: DbSession,
    q: str | None = Query(default=None, max_length=120),
) -> dict:
    query = select(User).order_by(User.username)
    if q:
        needle = f"%{q.strip()}%"
        query = query.where(User.username.ilike(needle) | User.display_name.ilike(needle))
    users = (await db.scalars(query)).all()
    if principal.user.role == "admin":
        return {"users": [user_dict(user) for user in users]}
    return {"users": [user_brief(user) for user in users if not user.disabled]}


@router.get("/{user_id}")
async def get_user(user_id: str, principal: AdminPrincipal, db: DbSession) -> dict:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="user not found")
    return {"user": user_dict(user)}


@router.post("")
async def create_user(body: UserCreate, principal: AdminPrincipal, db: DbSession) -> dict:
    username = body.username.lower()
    exists = await db.scalar(select(User.id).where(User.username == username))
    if exists:
        raise HTTPException(status_code=409, detail="email already exists")
    user = User(
        username=username,
        display_name=body.display_name.strip() or body.username,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    db.add(user)
    await db.flush()
    audit(
        db,
        actor=principal.user,
        action="user_create",
        resource_type="user",
        resource_id=user.id,
        detail={"username": username, "role": body.role},
        ip=principal.ip,
    )
    return {"user": user_dict(user)}


@router.patch("/{user_id}")
async def update_user(user_id: str, body: UserUpdate, principal: AdminPrincipal, db: DbSession) -> dict:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="user not found")
    if user.id == principal.user.id and (body.disabled is True or body.role == "user"):
        raise HTTPException(status_code=400, detail="you cannot disable or demote your own account")
    losing_admin = user.role == "admin" and (body.role == "user" or body.disabled is True)
    if losing_admin and await _active_admin_count(db) <= 1:
        raise HTTPException(status_code=400, detail="at least one active administrator is required")
    if body.display_name is not None:
        user.display_name = body.display_name.strip()
    if body.role is not None:
        user.role = body.role
    if body.disabled is not None:
        user.disabled = body.disabled
        if body.disabled:
            sessions = (await db.scalars(select(UserSession).where(UserSession.user_id == user.id))).all()
            for user_session in sessions:
                await db.delete(user_session)
            tokens = (await db.scalars(select(ApiToken).where(ApiToken.user_id == user.id))).all()
            for token in tokens:
                if token.revoked_at is None:
                    token.revoked_at = utcnow()
    audit(
        db,
        actor=principal.user,
        action="user_update",
        resource_type="user",
        resource_id=user.id,
        detail=body.model_dump(exclude_unset=True),
        ip=principal.ip,
    )
    return {"user": user_dict(user)}


@router.post("/{user_id}/password")
async def reset_password(user_id: str, body: ResetPassword, principal: AdminPrincipal, db: DbSession) -> dict:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="user not found")
    user.password_hash = hash_password(body.new_password)
    sessions = (await db.scalars(select(UserSession).where(UserSession.user_id == user.id))).all()
    for user_session in sessions:
        await db.delete(user_session)
    audit(db, actor=principal.user, action="password_reset", resource_type="user", resource_id=user.id, ip=principal.ip)
    return {"ok": True}


@router.delete("/{user_id}")
async def delete_user(user_id: str, principal: AdminPrincipal, db: DbSession) -> dict:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="user not found")
    if user.id == principal.user.id:
        raise HTTPException(status_code=400, detail="you cannot delete your own account")
    if user.role == "admin" and await _active_admin_count(db) <= 1:
        raise HTTPException(status_code=400, detail="at least one active administrator is required")
    # Content would cascade with the account, so require an explicit hand-over
    # first: disable the account instead, or delete its work separately.
    owned = {
        "libraries": await db.scalar(select(func.count(Library.id)).where(Library.created_by == user.id)),
        "documents": await db.scalar(select(func.count(Document.id)).where(Document.created_by == user.id)),
        "threads": await db.scalar(select(func.count(Thread.id)).where(Thread.author_id == user.id)),
        "posts": await db.scalar(select(func.count(Post.id)).where(Post.author_id == user.id)),
        "tasks": await db.scalar(select(func.count(BoardTask.id)).where(BoardTask.created_by == user.id)),
        "comments": await db.scalar(select(func.count(TaskComment.id)).where(TaskComment.author_id == user.id)),
    }
    blockers = {name: count for name, count in owned.items() if count}
    if blockers:
        raise HTTPException(
            status_code=409,
            detail={"message": "account owns content; disable it instead", "counts": blockers},
        )
    await db.delete(user)
    audit(
        db,
        actor=principal.user,
        action="user_delete",
        resource_type="user",
        resource_id=user_id,
        detail={"username": user.username},
        ip=principal.ip,
    )
    return {"ok": True}
