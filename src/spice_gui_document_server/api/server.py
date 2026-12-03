"""Public server identity, shown on the login and registration screens."""

from fastapi import APIRouter
from sqlalchemy import func, select

from .. import __version__
from ..models import User
from ..services.server_settings import get_profile
from .deps import DbSession

router = APIRouter(prefix="/api/server", tags=["server"])


@router.get("")
async def server_info(db: DbSession) -> dict:
    profile = await get_profile(db)
    user_count = await db.scalar(select(func.count(User.id)))
    return {
        "version": __version__,
        "lab_name": profile["lab_name"],
        "server_name": profile["server_name"],
        "description": profile["description"],
        "accent_color": profile["accent_color"],
        "setup_required": (user_count or 0) == 0,
        "registration": {
            "mode": profile["registration_mode"],
            "invite_required": profile["registration_mode"] == "invite",
            "open": profile["registration_mode"] == "open",
        },
    }
