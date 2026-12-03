"""Server identity defaults and single-row persistence."""

import secrets

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ServerSettings
from ..models.base import utcnow

REGISTRATION_MODES = ("invite", "open", "closed")


def default_profile() -> dict:
    return {
        "lab_name": "SPICE Lab",
        "server_name": "SPICE GUI Document Server",
        "description": "",
        "accent_color": "#2563eb",
        "registration_mode": "invite",
        "updated_at": None,
    }


def profile_dict(row: ServerSettings | None) -> dict:
    if row is None:
        return default_profile()
    return {
        "lab_name": row.lab_name,
        "server_name": row.server_name,
        "description": row.description,
        "accent_color": row.accent_color,
        "registration_mode": row.registration_mode,
        "updated_at": row.updated_at.replace(microsecond=0).isoformat() + "Z" if row.updated_at else None,
    }


async def get_profile(db: AsyncSession) -> dict:
    return profile_dict(await db.get(ServerSettings, 1))


async def get_or_create(db: AsyncSession) -> ServerSettings:
    row = await db.get(ServerSettings, 1)
    if row is None:
        row = ServerSettings(id=1)
        db.add(row)
        await db.flush()
    return row


def normalize_invite_code(code: str) -> str:
    return code.strip().upper().replace(" ", "")


def new_invite_code() -> str:
    first = secrets.token_hex(3).upper()
    second = secrets.token_hex(3).upper()
    return f"SGDS-{first}-{second}"


def invite_usable(invite) -> bool:
    if invite.revoked_at is not None:
        return False
    if invite.uses >= invite.max_uses:
        return False
    return not (invite.expires_at is not None and invite.expires_at <= utcnow())
