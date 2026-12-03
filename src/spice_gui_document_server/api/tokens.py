"""API tokens used by SPICE GUI to reach the server without a browser."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from ..models import ApiToken
from ..models.base import utcnow
from ..schemas.auth import ALL_SCOPES, TokenCreate
from ..services.events import audit
from ..services.security import issue_token
from ..services.serializers import iso
from .deps import CurrentPrincipal, DbSession

router = APIRouter(prefix="/api/tokens", tags=["tokens"])


def token_dict(token: ApiToken) -> dict:
    return {
        "id": token.id,
        "name": token.name,
        "prefix": token.prefix,
        "scopes": token.scopes or [],
        "created_at": iso(token.created_at),
        "expires_at": iso(token.expires_at),
        "last_used_at": iso(token.last_used_at),
        "revoked_at": iso(token.revoked_at),
        "user_id": token.user_id,
    }


def _validate_scopes(scopes: list[str]) -> list[str]:
    if not scopes:
        return list(ALL_SCOPES)
    if "*" in scopes:
        return ["*"]
    unknown = sorted(set(scopes) - set(ALL_SCOPES))
    if unknown:
        raise HTTPException(status_code=400, detail=f"unknown scopes: {', '.join(unknown)}")
    return sorted(set(scopes))


@router.get("/scopes")
async def list_scopes() -> dict:
    return {"scopes": [{"id": scope, "description": scope} for scope in ALL_SCOPES]}


@router.get("")
async def list_tokens(
    principal: CurrentPrincipal,
    db: DbSession,
    user_id: str | None = Query(default=None),
) -> dict:
    target = principal.user.id
    if user_id and user_id != principal.user.id:
        if principal.user.role != "admin":
            raise HTTPException(status_code=403, detail="administrator access required")
        target = user_id
    tokens = (await db.scalars(select(ApiToken).where(ApiToken.user_id == target).order_by(ApiToken.created_at.desc()))).all()
    return {"tokens": [token_dict(token) for token in tokens]}


@router.post("")
async def create_token(body: TokenCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    issued = issue_token()
    token = ApiToken(
        user_id=principal.user.id,
        name=body.name.strip(),
        prefix=issued.prefix,
        secret_hash=issued.secret_hash,
        scopes=_validate_scopes(body.scopes),
        expires_at=(utcnow() + timedelta(days=body.expires_in_days)) if body.expires_in_days else None,
    )
    db.add(token)
    await db.flush()
    audit(
        db,
        actor=principal.user,
        action="token_create",
        resource_type="api_token",
        resource_id=token.id,
        detail={"name": token.name},
        ip=principal.ip,
    )
    return {"token": issued.token, "meta": token_dict(token)}


@router.post("/{token_id}/rotate")
async def rotate_token(token_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    token = await db.get(ApiToken, token_id)
    if token is None:
        raise HTTPException(status_code=404, detail="token not found")
    if token.user_id != principal.user.id and principal.user.role != "admin":
        raise HTTPException(status_code=404, detail="token not found")
    if token.revoked_at is not None:
        raise HTTPException(status_code=409, detail="token is revoked")
    issued = issue_token()
    token.prefix = issued.prefix
    token.secret_hash = issued.secret_hash
    audit(db, actor=principal.user, action="token_rotate", resource_type="api_token", resource_id=token.id, ip=principal.ip)
    return {"token": issued.token, "meta": token_dict(token)}


@router.delete("/{token_id}")
async def revoke_token(token_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    token = await db.get(ApiToken, token_id)
    if token is None:
        raise HTTPException(status_code=404, detail="token not found")
    if token.user_id != principal.user.id and principal.user.role != "admin":
        raise HTTPException(status_code=404, detail="token not found")
    if token.revoked_at is None:
        token.revoked_at = utcnow()
        audit(db, actor=principal.user, action="token_revoke", resource_type="api_token", resource_id=token.id, ip=principal.ip)
    return {"ok": True, "token": token_dict(token)}
