"""Shared FastAPI dependencies: database session, authentication, scopes."""

import hmac
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import Base  # noqa: F401  (re-exported for convenience)
from ..models import ApiToken, User
from ..models import Session as UserSession
from ..models.base import utcnow
from ..services.security import hash_secret, parse_token, secret_matches

SESSION_COOKIE = "sgds_session"
CSRF_HEADER = "x-sgds-csrf"
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
ALLOWED_SCOPES = "*"


@dataclass(frozen=True)
class Principal:
    user: User
    auth_kind: Literal["session", "token"]
    scopes: frozenset[str] = field(default_factory=frozenset)
    token_id: str | None = None
    session_id: str | None = None
    csrf_token: str | None = None
    ip: str = ""


async def get_db(request: Request):
    factory = request.app.state.session_factory
    async with factory() as db:
        try:
            yield db
            await db.commit()
        except Exception:
            await db.rollback()
            raise


DbSession = Annotated[AsyncSession, Depends(get_db)]


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return request.client.host if request.client else ""


async def resolve_principal(
    request: Request,
    db: AsyncSession,
    *,
    allow_query_token: bool = False,
) -> Principal | None:
    authorization = request.headers.get("authorization", "")
    raw_token: str | None = None
    if authorization.lower().startswith("bearer "):
        raw_token = authorization[7:].strip()
    elif allow_query_token:
        raw_token = request.query_params.get("token")

    if raw_token:
        parsed = parse_token(raw_token)
        if parsed is None:
            raise HTTPException(status_code=401, detail="malformed API token")
        public_id, secret = parsed
        token = await db.scalar(select(ApiToken).where(ApiToken.prefix == f"sgds_{public_id}_"))
        if token is None or token.revoked_at is not None:
            raise HTTPException(status_code=401, detail="invalid API token")
        if token.expires_at is not None and token.expires_at <= utcnow():
            raise HTTPException(status_code=401, detail="API token expired")
        if not secret_matches(secret, token.secret_hash):
            raise HTTPException(status_code=401, detail="invalid API token")
        user = await db.get(User, token.user_id)
        if user is None or user.disabled:
            raise HTTPException(status_code=401, detail="account disabled")
        now = utcnow()
        if token.last_used_at is None or now - token.last_used_at > timedelta(seconds=60):
            token.last_used_at = now
        return Principal(
            user=user,
            auth_kind="token",
            scopes=frozenset(token.scopes or []),
            token_id=token.id,
            ip=client_ip(request),
        )

    cookie = request.cookies.get(SESSION_COOKIE)
    if not cookie:
        return None
    user_session = await db.scalar(select(UserSession).where(UserSession.token_hash == hash_secret(cookie)))
    if user_session is None:
        return None
    if user_session.expires_at <= utcnow():
        await db.delete(user_session)
        return None
    user = await db.get(User, user_session.user_id)
    if user is None or user.disabled:
        return None
    now = utcnow()
    if now - user_session.last_seen_at > timedelta(seconds=60):
        user_session.last_seen_at = now
    return Principal(
        user=user,
        auth_kind="session",
        scopes=frozenset({ALLOWED_SCOPES}),
        session_id=user_session.id,
        csrf_token=user_session.csrf_token,
        ip=client_ip(request),
    )


async def get_principal(request: Request, db: DbSession) -> Principal:
    principal = await resolve_principal(request, db)
    if principal is None:
        raise HTTPException(status_code=401, detail="authentication required")
    if principal.auth_kind == "session" and request.method in MUTATING_METHODS:
        supplied = request.headers.get(CSRF_HEADER)
        if not supplied or not principal.csrf_token or not hmac.compare_digest(supplied, principal.csrf_token):
            raise HTTPException(status_code=403, detail="CSRF token missing or invalid")
    return principal


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


async def get_token_principal(principal: CurrentPrincipal) -> Principal:
    """File content is reachable only with an API token, never a web session."""
    if principal.auth_kind != "token":
        raise HTTPException(
            status_code=403,
            detail="file content requires an API token; the web file manager shows metadata only",
        )
    return principal


TokenPrincipal = Annotated[Principal, Depends(get_token_principal)]


async def require_admin(principal: CurrentPrincipal) -> Principal:
    if principal.user.role != "admin":
        raise HTTPException(status_code=403, detail="administrator access required")
    return principal


AdminPrincipal = Annotated[Principal, Depends(require_admin)]


def require_scope(scope: str):
    async def dependency(principal: CurrentPrincipal) -> Principal:
        if principal.auth_kind == "token" and ALLOWED_SCOPES not in principal.scopes and scope not in principal.scopes:
            raise HTTPException(status_code=403, detail=f"token missing scope: {scope}")
        return principal

    return dependency


def session_expiry(settings, now: datetime | None = None) -> datetime:
    return (now or utcnow()) + timedelta(days=settings.session_days)
