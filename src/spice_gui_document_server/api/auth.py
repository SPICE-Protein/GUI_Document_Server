"""Setup, login, invitation-based registration and password changes."""

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Invite, Library, LibraryMember, User
from ..models import Session as UserSession
from ..models.base import utcnow
from ..schemas.admin import RegisterRequest
from ..schemas.auth import LoginRequest, PasswordChange, ProfileUpdate, SetupRequest
from ..services.events import audit, emit
from ..services.security import (
    hash_password,
    hash_secret,
    random_secret,
    verify_password,
)
from ..services.serializers import iso, user_dict
from ..services.server_settings import (
    get_or_create,
    get_profile,
    invite_usable,
    normalize_invite_code,
)
from .deps import (
    CSRF_HEADER,
    SESSION_COOKIE,
    CurrentPrincipal,
    DbSession,
    resolve_principal,
    session_expiry,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _start_session(response: Response, request: Request, user: User, db: AsyncSession) -> UserSession:
    settings = request.app.state.settings
    token = random_secret(32)
    user_session = UserSession(
        user_id=user.id,
        token_hash=hash_secret(token),
        csrf_token=random_secret(32),
        expires_at=session_expiry(settings),
    )
    db.add(user_session)
    user.last_login_at = utcnow()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int((user_session.expires_at - utcnow()).total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        path="/",
    )
    return user_session


def _session_payload(user: User, user_session: UserSession) -> dict:
    return {
        "user": user_dict(user),
        "csrf": user_session.csrf_token,
        "csrf_header": CSRF_HEADER,
        "expires_at": iso(user_session.expires_at),
    }


@router.get("/status")
async def status(request: Request, db: DbSession) -> dict:
    user_count = await db.scalar(select(func.count(User.id)))
    profile = await get_profile(db)
    principal = await resolve_principal(request, db)
    return {
        "app": request.app.state.settings.app_name,
        "setup_required": (user_count or 0) == 0,
        "user": user_dict(principal.user) if principal else None,
        "csrf": principal.csrf_token if principal and principal.auth_kind == "session" else None,
        "auth": principal.auth_kind if principal else None,
        "scopes": sorted(principal.scopes) if principal else [],
        "server": {
            "lab_name": profile["lab_name"],
            "server_name": profile["server_name"],
            "description": profile["description"],
            "accent_color": profile["accent_color"],
        },
        "registration": {
            "mode": profile["registration_mode"],
            "invite_required": profile["registration_mode"] == "invite",
            "open": profile["registration_mode"] == "open",
        },
    }


@router.post("/setup")
async def setup(body: SetupRequest, request: Request, response: Response, db: DbSession) -> dict:
    user_count = await db.scalar(select(func.count(User.id)))
    if (user_count or 0) > 0:
        raise HTTPException(status_code=409, detail="setup has already been completed")
    user = User(
        username=body.username.lower(),
        display_name=body.display_name.strip() or body.username,
        password_hash=hash_password(body.password),
        role="admin",
    )
    db.add(user)
    await db.flush()
    profile = await get_or_create(db)
    if body.lab_name and body.lab_name.strip():
        profile.lab_name = body.lab_name.strip()
    profile.updated_by = user.id
    user_session = _start_session(response, request, user, db)
    audit(
        db, actor=user, action="setup", resource_type="user", resource_id=user.id, ip=request.client.host if request.client else ""
    )
    await db.flush()
    return _session_payload(user, user_session)


@router.post("/register")
async def register(body: RegisterRequest, request: Request, response: Response, db: DbSession) -> dict:
    user_count = await db.scalar(select(func.count(User.id)))
    if (user_count or 0) == 0:
        raise HTTPException(status_code=409, detail="complete server setup first")
    profile = await get_profile(db)
    mode = profile["registration_mode"]
    if mode == "closed":
        raise HTTPException(status_code=403, detail="registration is closed on this server")

    invite: Invite | None = None
    if mode == "invite":
        if not body.invite_code:
            raise HTTPException(status_code=400, detail="an invitation code is required")
        code = normalize_invite_code(body.invite_code)
        invite = await db.scalar(select(Invite).where(Invite.code == code))
        if invite is None or not invite_usable(invite):
            raise HTTPException(status_code=403, detail="invalid, exhausted or expired invitation code")

    username = body.username.lower()
    if await db.scalar(select(User.id).where(User.username == username)):
        raise HTTPException(status_code=409, detail="email already exists")

    user = User(
        username=username,
        display_name=body.display_name.strip() or body.username,
        password_hash=hash_password(body.password),
        role=invite.role if invite else "user",
    )
    db.add(user)
    await db.flush()

    joined_library: Library | None = None
    if invite is not None:
        used = await db.execute(
            update(Invite)
            .where(
                Invite.id == invite.id,
                Invite.revoked_at.is_(None),
                Invite.uses < Invite.max_uses,
            )
            .values(uses=Invite.uses + 1)
        )
        if used.rowcount != 1:
            raise HTTPException(status_code=403, detail="invitation code has been exhausted")
        if invite.library_id:
            joined_library = await db.get(Library, invite.library_id)
            if joined_library is not None:
                existing = await db.get(LibraryMember, (joined_library.id, user.id))
                if existing is None:
                    db.add(
                        LibraryMember(
                            library_id=joined_library.id,
                            user_id=user.id,
                            role=invite.library_role,
                        )
                    )

    user_session = _start_session(response, request, user, db)
    audit(
        db,
        actor=user,
        action="register",
        resource_type="user",
        resource_id=user.id,
        detail={"invite_id": invite.id if invite else None},
        ip=request.client.host if request.client else "",
    )
    emit(
        db,
        library_id=joined_library.id if joined_library else None,
        type_="user.registered",
        payload={"user_id": user.id, "username": username, "invite_id": invite.id if invite else None},
        actor=user,
    )
    await db.flush()
    payload = _session_payload(user, user_session)
    if joined_library is not None:
        payload["library"] = {"id": joined_library.id, "name": joined_library.name}
    return payload


@router.post("/login")
async def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> dict:
    user = await db.scalar(select(User).where(User.username == body.username.strip().lower()))
    if user is None or user.disabled or not verify_password(user.password_hash, body.password):
        audit(
            db,
            actor=None,
            action="login_failed",
            resource_type="user",
            detail={"username": body.username[:64]},
            ip=request.client.host if request.client else "",
        )
        await db.flush()
        raise HTTPException(status_code=401, detail="invalid email or password")
    user_session = _start_session(response, request, user, db)
    audit(
        db, actor=user, action="login", resource_type="user", resource_id=user.id, ip=request.client.host if request.client else ""
    )
    await db.flush()
    return _session_payload(user, user_session)


@router.post("/logout")
async def logout(principal: CurrentPrincipal, request: Request, response: Response, db: DbSession) -> dict:
    if principal.session_id:
        user_session = await db.get(UserSession, principal.session_id)
        if user_session is not None:
            await db.delete(user_session)
    audit(
        db, actor=principal.user, action="logout", resource_type="session", resource_id=principal.session_id or "", ip=principal.ip
    )
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
async def me(principal: CurrentPrincipal) -> dict:
    return {
        "user": user_dict(principal.user),
        "auth": principal.auth_kind,
        "csrf": principal.csrf_token,
        "scopes": sorted(principal.scopes),
        "token_id": principal.token_id,
    }


@router.patch("/me")
async def update_me(body: ProfileUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    user = principal.user
    if body.email is not None:
        email = body.email.strip().lower()
        if email != user.username:
            exists = await db.scalar(select(User.id).where(User.username == email, User.id != user.id))
            if exists:
                raise HTTPException(status_code=409, detail="email already exists")
            user.username = email
    if body.display_name is not None:
        user.display_name = body.display_name.strip() or user.username
    if "orcid" in body.model_fields_set:
        orcid = body.orcid or ""
        if orcid:
            taken = await db.scalar(select(User.id).where(User.orcid == orcid, User.id != user.id))
            if taken is not None:
                raise HTTPException(status_code=409, detail="ORCID iD is already linked to another account")
            user.orcid = orcid
        else:
            user.orcid = None
    audit(
        db,
        actor=user,
        action="profile_update",
        resource_type="user",
        resource_id=user.id,
        detail=body.model_dump(exclude_unset=True),
        ip=principal.ip,
    )
    await db.flush()
    return {"user": user_dict(user)}


@router.post("/password")
async def change_password(body: PasswordChange, principal: CurrentPrincipal, db: DbSession) -> dict:
    if not verify_password(principal.user.password_hash, body.current_password):
        raise HTTPException(status_code=403, detail="current password is incorrect")
    principal.user.password_hash = hash_password(body.new_password)
    sessions = (await db.scalars(select(UserSession).where(UserSession.user_id == principal.user.id))).all()
    for user_session in sessions:
        if user_session.id != principal.session_id:
            await db.delete(user_session)
    audit(db, actor=principal.user, action="password_change", resource_type="user", resource_id=principal.user.id, ip=principal.ip)
    return {"ok": True}
